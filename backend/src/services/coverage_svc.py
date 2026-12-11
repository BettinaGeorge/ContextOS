import asyncio
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import groq
from sqlalchemy.ext.asyncio import AsyncSession

from src.coverage.drift import DELETED, Drift, new_in_spec, requirement_drift
from src.coverage.links import (
    Link,
    Record,
    base_path,
    best_chunks,
    commit_links,
    file_mention_links,
    tasks_for,
)
from src.coverage.requirements import (
    Requirement,
    parse_requirements,
    parse_tasks,
    rebuild_text,
    spec_folder,
    spec_number,
)
from src.llm.groq_client import EvidenceItem, GroqClient
from src.llm.voyage_client import VoyageClient
from src.models.artifact import Artifact, ArtifactType
from src.models.coverage import CoverageRun, CoverageStatus, RequirementCoverage, RunStatus
from src.repositories.artifact_repository import ArtifactRepository
from src.repositories.coverage_repository import CoverageRepository
from src.services.retrieval_svc import reciprocal_rank_fusion

NOTION_PREFIX = "notion:"
MAX_EXPLICIT = 6
MAX_INFERRED = 5
# Deep enough that real code survives once intent documents are filtered out: on this
# repository a depth of 12 often left nothing (found in the first real run).
RETRIEVAL_DEPTH = 40
# Files that state intent (specs, decisions, READMEs, handoff notes), not implementation. A
# requirement can't be proven built by a document that describes it (specs/004 FR-005).
INTENT_FOLDERS = ("specs/", ".specify/", "docs/")
PROSE_EXTENSIONS = (".md", ".mdx", ".txt", ".rst")
# Vercel Hobby cuts a function at 300s (ADR-009); stop starting new judgments after this.
WORK_BUDGET_SECONDS = 150.0
# Keeps one judgment well inside Groq's free-tier tokens-per-minute (plan.md, Risks).
EVIDENCE_CHARS = 1200

STATUS_RE = re.compile(r"STATUS:\s*(done|partial|missing|needs_human)\b", re.IGNORECASE)
REASON_RE = re.compile(r"REASON:\s*(.+)", re.IGNORECASE | re.DOTALL)
CITE_RE = re.compile(r"\[cite:([^\]]+)\]")
# The model sometimes names an item as (artifact_id="...") in prose; that is noise to a reader.
STRAY_ID_RE = re.compile(r'\s*\(?artifact_id="[^"]*"\)?')
# Provider hiccups that a later step should simply retry (FR-011).
TRANSIENT_ERRORS = (groq.RateLimitError, groq.APIConnectionError, groq.InternalServerError)

NO_EVIDENCE_REASON = "No implementing evidence was found in the connected sources."
UNPARSEABLE_REASON = "The automatic check gave no usable answer; a person should look at this."
UNCITED_REASON = (
    "The automatic check claimed this is built but cited nothing it was shown; "
    "a person should confirm."
)


class SpecNotFoundError(Exception):
    pass


class NoRequirementsError(Exception):
    pass


class ModelUnavailableError(Exception):
    """The model provider refused for a reason that retrying won't fix (key, model, access)."""


@dataclass
class SpecSummary:
    spec_ref: str
    title: str
    source_url: str
    kind: str  # "repo" | "notion"
    latest_run: CoverageRun | None


@dataclass
class _Spec:
    ref: str
    title: str
    url: str
    text: str
    path: str | None
    artifact_id: uuid.UUID | None


def _record(a: Artifact) -> Record:
    path = base_path(a.source_artifact_id) if a.artifact_type == ArtifactType.source_file else None
    return Record(str(a.id), str(a.artifact_type), path, a.title, a.content)


def _is_intent_doc(a: Artifact) -> bool:
    if a.artifact_type == ArtifactType.document:
        return True
    if a.artifact_type != ArtifactType.source_file:
        return False
    path = base_path(a.source_artifact_id)
    return path.startswith(INTENT_FOLDERS) or path.lower().endswith(PROSE_EXTENSIONS)


def _evidence_item(a: Artifact, origin: str, why: str) -> dict:
    return {
        "artifact_id": str(a.id),
        "title": a.title,
        "source_url": a.source_url,
        "artifact_type": str(a.artifact_type),
        "origin": origin,
        "why": why,
        # What the cited content was when this run started (specs/005 FR-001).
        "checksum": a.checksum,
    }


@dataclass
class Judgment:
    status: CoverageStatus
    reason: str
    cited: list[str]


def parse_judgment(reply: str, shown_ids: set[str]) -> Judgment:
    """FR-006 to FR-008. Only ids that were in the evidence sent count as citations
    (Principle I); done or partial without one becomes needs_human."""
    status_match = STATUS_RE.search(reply)
    if status_match is None:
        return Judgment(CoverageStatus.needs_human, UNPARSEABLE_REASON, [])
    status = CoverageStatus(status_match.group(1).lower())
    reason_match = REASON_RE.search(reply)
    raw_reason = reason_match.group(1) if reason_match else ""
    cited = [i for i in dict.fromkeys(CITE_RE.findall(raw_reason)) if i in shown_ids]
    reason = (
        " ".join(STRAY_ID_RE.sub("", CITE_RE.sub("", raw_reason)).split()) or "No reason given."
    )
    if status in (CoverageStatus.done, CoverageStatus.partial) and not cited:
        return Judgment(CoverageStatus.needs_human, UNCITED_REASON, [])
    return Judgment(status, reason, cited)


class CoverageService:
    """The spec coverage map (specs/004, ADR-010). Starting a run is cheap and deterministic:
    parse, link explicitly, retrieve. Judging happens later, in time-boxed steps."""

    def __init__(
        self,
        session: AsyncSession,
        voyage_client: VoyageClient | None = None,
        groq_client: GroqClient | None = None,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._artifacts = ArtifactRepository(session)
        self._coverage = CoverageRepository(session)
        self._voyage_client = voyage_client
        self._groq_client = groq_client
        self._clock = clock

    @property
    def _groq(self) -> GroqClient:
        if self._groq_client is None:
            self._groq_client = GroqClient()
        return self._groq_client

    async def get_run(
        self, workspace_id: uuid.UUID, run_id: uuid.UUID
    ) -> tuple[CoverageRun, list[RequirementCoverage]] | None:
        run = await self._coverage.get_run(workspace_id, run_id)
        if run is None:
            return None
        return run, await self._coverage.requirements(workspace_id, run_id)

    async def drift(
        self, workspace_id: uuid.UUID, rows: list[RequirementCoverage], spec_ref: str
    ) -> tuple[dict[str, Drift | None], list[Requirement]]:
        """specs/005: compare a run with the workspace as it is now. No model calls."""
        try:
            current = parse_requirements((await self._load(workspace_id, spec_ref)).text)
        except SpecNotFoundError:
            current = []
        current_text = {r.key: r.text for r in current}
        cited_ids = {e["artifact_id"] for r in rows for e in r.evidence if e.get("cited")}
        checksums: dict[str, object] = {}
        for artifact_id in cited_ids:
            artifact = await self._artifacts.get_by_id(workspace_id, uuid.UUID(artifact_id))
            checksums[artifact_id] = DELETED if artifact is None else artifact.checksum
        per_key = {
            r.req_key: requirement_drift(
                r.status, r.text, current_text.get(r.req_key), r.evidence, checksums
            )
            for r in rows
        }
        return per_key, new_in_spec({r.req_key for r in rows}, current)

    async def work(
        self,
        workspace_id: uuid.UUID,
        run_id: uuid.UUID,
        budget_seconds: float = WORK_BUDGET_SECONDS,
    ) -> tuple[CoverageRun, list[RequirementCoverage]] | None:
        """One time-boxed step (FR-010): judge pending requirements until the budget is spent
        or the provider asks us to slow down (FR-011), then report progress."""
        run = await self._coverage.get_run(workspace_id, run_id)
        if run is None:
            return None
        deadline = self._clock() + budget_seconds
        for row in await self._coverage.pending(workspace_id, run_id):
            if self._clock() >= deadline:
                break
            try:
                judgment = await self._judge(workspace_id, row)
            except TRANSIENT_ERRORS:
                break
            except groq.BadRequestError:
                # This one request was rejected (for example, too long): one requirement
                # must not stall the run forever.
                judgment = Judgment(CoverageStatus.needs_human, UNPARSEABLE_REASON, [])
            except groq.APIStatusError as exc:
                # A rejected key or a retired model fails every requirement the same way.
                # Calling that "needs a human" 27 times would hide the real problem.
                raise ModelUnavailableError(str(exc)) from exc
            cited = set(judgment.cited)
            row.status = judgment.status
            row.reason = judgment.reason
            row.evidence = [{**e, "cited": e["artifact_id"] in cited} for e in row.evidence]
            row.judged_at = datetime.now(UTC)
            await self._coverage.commit()

        rows = await self._coverage.requirements(workspace_id, run_id)
        if run.status == RunStatus.running and all(
            r.status != CoverageStatus.pending for r in rows
        ):
            run.status = RunStatus.complete
            run.completed_at = datetime.now(UTC)
            await self._coverage.commit()
        return run, rows

    async def _judge(self, workspace_id: uuid.UUID, row: RequirementCoverage) -> Judgment:
        evidence = []
        for item in row.evidence:
            artifact = await self._artifacts.get_by_id(workspace_id, uuid.UUID(item["artifact_id"]))
            if artifact is not None:
                evidence.append(
                    EvidenceItem(
                        artifact_id=item["artifact_id"],
                        artifact_type=item["artifact_type"],
                        source_url=item["source_url"],
                        origin=item["origin"],
                        content=f"{artifact.title}\n{artifact.content[:EVIDENCE_CHARS]}",
                    )
                )
        if not evidence:
            return Judgment(CoverageStatus.missing, NO_EVIDENCE_REASON, [])
        reply = await asyncio.to_thread(
            self._groq.judge_requirement, row.req_key, row.text, evidence
        )
        return parse_judgment(reply, {e.artifact_id for e in evidence})

    @property
    def _voyage(self) -> VoyageClient:
        if self._voyage_client is None:
            self._voyage_client = VoyageClient()
        return self._voyage_client

    async def list_specs(self, workspace_id: uuid.UUID) -> list[SpecSummary]:
        latest = await self._coverage.latest_runs(workspace_id)
        specs = []
        for path in await self._artifacts.list_spec_file_paths(workspace_id):
            spec = await self._load(workspace_id, path)
            specs.append(SpecSummary(path, spec.title, spec.url, "repo", latest.get(path)))
        for doc in await self._artifacts.list_by_workspace(workspace_id, ArtifactType.document):
            if parse_requirements(doc.content):
                ref = f"{NOTION_PREFIX}{doc.id}"
                specs.append(SpecSummary(ref, doc.title, doc.source_url, "notion", latest.get(ref)))
        return specs

    async def start_run(self, workspace_id: uuid.UUID, spec_ref: str) -> CoverageRun:
        spec = await self._load(workspace_id, spec_ref)
        requirements = parse_requirements(spec.text)
        if not requirements:
            raise NoRequirementsError(spec_ref)

        number = spec_number(spec.path) if spec.path else None
        folder = spec_folder(spec.path) if spec.path else None
        tasks = []
        if folder:
            pieces = await self._artifacts.list_file_pieces(workspace_id, [f"{folder}tasks.md"])
            tasks = parse_tasks(rebuild_text([(p.source_url, p.content) for p in pieces]))
        history = await self._artifacts.list_by_workspace(
            workspace_id, ArtifactType.commit
        ) + await self._artifacts.list_by_workspace(workspace_id, ArtifactType.pull_request)

        embeddings = self._embed([r.text for r in requirements])
        rows = []
        for position, requirement in enumerate(requirements):
            linked_tasks = tasks_for(requirement, tasks)
            explicit = await self._explicit(
                workspace_id, requirement, number, linked_tasks, history
            )
            inferred = await self._inferred(
                workspace_id,
                requirement,
                embeddings[position] if embeddings else None,
                exclude={item["artifact_id"] for item in explicit} | {str(spec.artifact_id)},
            )
            rows.append(
                RequirementCoverage(
                    position=position,
                    req_key=requirement.key,
                    text=requirement.text,
                    line=requirement.line,
                    status=CoverageStatus.pending,
                    evidence=explicit + inferred,
                    task_claims=[{"task_id": t.task_id, "done": t.done} for t in linked_tasks],
                )
            )

        run = CoverageRun(
            workspace_id=workspace_id,
            spec_ref=spec.ref,
            spec_title=spec.title,
            spec_url=spec.url,
            status=RunStatus.running,
            vector_search=embeddings is not None,
        )
        await self._coverage.create(run, rows)
        return run

    async def _load(self, workspace_id: uuid.UUID, spec_ref: str) -> _Spec:
        if spec_ref.startswith(NOTION_PREFIX):
            try:
                artifact_id = uuid.UUID(spec_ref.removeprefix(NOTION_PREFIX))
            except ValueError as exc:
                raise SpecNotFoundError(spec_ref) from exc
            doc = await self._artifacts.get_by_id(workspace_id, artifact_id)
            if doc is None or doc.artifact_type != ArtifactType.document:
                raise SpecNotFoundError(spec_ref)
            return _Spec(spec_ref, doc.title, doc.source_url, doc.content, None, doc.id)

        pieces = await self._artifacts.list_file_pieces(workspace_id, [spec_ref])
        if not pieces:
            raise SpecNotFoundError(spec_ref)
        url = pieces[0].source_url.split("#L", 1)[0]
        text = rebuild_text([(p.source_url, p.content) for p in pieces])
        heading = next((ln for ln in text.splitlines() if ln.startswith("# ")), "")
        title = heading.removeprefix("# ").removeprefix("Feature Specification: ") or spec_ref
        return _Spec(spec_ref, title, url, text, spec_ref, None)

    async def _explicit(
        self,
        workspace_id: uuid.UUID,
        requirement: Requirement,
        number: str | None,
        linked_tasks: list,
        history: list[Artifact],
    ) -> list[dict]:
        """FR-004, in its stated order: files a linked task lists, then commits and PRs, then
        code naming spec number and key. Intent documents never count as evidence."""
        by_id: dict[str, Artifact] = {}
        links: list[Link] = []

        task_paths = sorted({p for t in linked_tasks for p in t.paths})
        listed = [
            a
            for a in await self._artifacts.list_file_pieces(workspace_id, task_paths)
            if not _is_intent_doc(a)
        ]
        by_id.update({str(a.id): a for a in listed})
        for record in best_chunks(requirement, [_record(a) for a in listed]):
            owners = [t.task_id for t in linked_tasks if record.path in t.paths]
            links.append(Link(record.artifact_id, f"listed in task {', '.join(owners)}"))

        by_id.update({str(a.id): a for a in history})
        task_ids = {t.task_id for t in linked_tasks}
        links += commit_links(requirement, number, task_ids, [_record(a) for a in history])

        mentions = [
            a
            for a in await self._artifacts.list_source_files_containing(
                workspace_id, requirement.key
            )
            if not _is_intent_doc(a)
        ]
        by_id.update({str(a.id): a for a in mentions})
        links += file_mention_links(requirement, number, [_record(a) for a in mentions])

        seen: set[str] = set()
        items = []
        for link in links:
            if link.artifact_id in seen:
                continue
            seen.add(link.artifact_id)
            items.append(_evidence_item(by_id[link.artifact_id], "explicit", link.why))
        return items[:MAX_EXPLICIT]

    async def _inferred(
        self,
        workspace_id: uuid.UUID,
        requirement: Requirement,
        embedding: list[float] | None,
        exclude: set[str],
    ) -> list[dict]:
        """FR-005: the existing keyword + vector retrieval, labeled inferred."""
        keyword = await self._artifacts.search_fulltext(
            workspace_id, requirement.text, limit=RETRIEVAL_DEPTH
        )
        vector = (
            await self._artifacts.search_by_embedding(
                workspace_id, embedding, limit=RETRIEVAL_DEPTH
            )
            if embedding is not None
            else []
        )
        fused = reciprocal_rank_fusion(keyword, vector, limit=RETRIEVAL_DEPTH)
        items = [
            _evidence_item(a, "inferred", "similar wording (search match)")
            for a in fused
            if str(a.id) not in exclude and not _is_intent_doc(a)
        ]
        return items[:MAX_INFERRED]

    def _embed(self, texts: list[str]) -> list[list[float]] | None:
        """All requirement texts in one request (ADR-010): Voyage's free tier allows 3 a
        minute. If it fails, the run continues on keyword search alone."""
        try:
            return self._voyage.embed_queries_once(texts)
        except Exception:  # noqa: BLE001 — any embedding failure degrades to keyword-only
            return None
