"""specs/004 US1/US3: starting a coverage run parses the spec, finds explicit evidence by the
FR-004 rules, adds labeled inferred evidence, and never uses intent documents as evidence."""

import pytest

from src.models.artifact import EMBEDDING_DIM, Artifact, ArtifactType, SourceSystem
from src.models.coverage import CoverageStatus
from src.models.workspace import Workspace
from src.repositories.coverage_repository import CoverageRepository
from src.services.coverage_svc import CoverageService, NoRequirementsError, SpecNotFoundError

SPEC_PATH = "specs/003-retry/spec.md"
SPEC = """# Feature Specification: Retry jobs

- **FR-001**: System MUST retry failed ingestion jobs with backoff.
- **FR-002**: System MUST export coverage as a spreadsheet.
"""
TASKS = """- [x] T010 [US1] Retry with backoff (FR-001) in `backend/src/retry.py`
- [ ] T011 Export (FR-002) in `backend/src/export.py`
"""


class FakeVoyage:
    def __init__(self, fail=False):
        self.calls = 0
        self.fail = fail

    def embed_queries_once(self, texts):
        self.calls += 1
        if self.fail:
            raise RuntimeError("rate limited")
        return [[0.1] * EMBEDDING_DIM for _ in texts]


def gh(workspace, kind, sid, title, content, url=None):
    return Artifact(
        workspace_id=workspace.id,
        source_system=SourceSystem.github,
        artifact_type=kind,
        source_artifact_id=sid,
        title=title,
        content=content,
        source_url=url or f"https://github.com/acme/w/{sid}",
    )


@pytest.fixture
async def workspace(db_session):
    ws = Workspace(owner_user_id="coverage-user", name="Coverage")
    db_session.add(ws)
    await db_session.commit()
    await db_session.refresh(ws)
    db_session.add_all(
        [
            # The spec is stored as two overlapping chunks.
            gh(ws, ArtifactType.source_file, f"{SPEC_PATH}#chunk0", SPEC_PATH,
               "\n".join(SPEC.splitlines()[0:3]), f"https://github.com/acme/w/blob/HEAD/{SPEC_PATH}#L1-L3"),
            gh(ws, ArtifactType.source_file, f"{SPEC_PATH}#chunk1", SPEC_PATH,
               "\n".join(SPEC.splitlines()[2:4]), f"https://github.com/acme/w/blob/HEAD/{SPEC_PATH}#L3-L4"),
            gh(ws, ArtifactType.source_file, "specs/003-retry/tasks.md", "tasks.md", TASKS),
            gh(ws, ArtifactType.source_file, "backend/src/retry.py", "retry.py",
               "def retry_failed_ingestion_jobs(): backoff()"),
            gh(ws, ArtifactType.commit, "abc123", "Retry with backoff (003 T010)",
               "Retry with backoff (003 T010)"),
            gh(ws, ArtifactType.commit, "def456", "Unrelated FR-001 cleanup", "no spec number"),
            gh(ws, ArtifactType.source_file, "docs/prd.md", "prd.md",
               "retry failed ingestion jobs with backoff FR-001 003"),
            gh(ws, ArtifactType.source_file, "README.md", "README.md",
               "ContextOS will retry failed ingestion jobs with backoff"),
        ]
    )  # fmt: skip
    await db_session.commit()
    return ws


@pytest.mark.asyncio
async def test_start_run_links_explicit_then_inferred(db_session, workspace):
    voyage = FakeVoyage()
    run = await CoverageService(db_session, voyage).start_run(workspace.id, SPEC_PATH)

    assert voyage.calls == 1  # one batch for the whole spec
    assert run.vector_search is True
    assert run.spec_title == "Retry jobs"
    rows = await CoverageRepository(db_session).requirements(workspace.id, run.id)
    assert [(r.req_key, r.line, r.status) for r in rows] == [
        ("FR-001", 3, CoverageStatus.pending),
        ("FR-002", 4, CoverageStatus.pending),
    ]

    fr1 = rows[0]
    explicit = {e["title"]: e["why"] for e in fr1.evidence if e["origin"] == "explicit"}
    assert explicit == {
        "retry.py": "listed in task T010",
        "Retry with backoff (003 T010)": "names spec 003 and task T010",
    }
    assert fr1.task_claims == [{"task_id": "T010", "done": True}]

    titles = [e["title"] for r in rows for e in r.evidence]
    assert (
        "prd.md" not in titles
        and "README.md" not in titles
        and "tasks.md" not in titles
        and SPEC_PATH not in titles
    )
    assert "Unrelated FR-001 cleanup" not in explicit
    assert all(e["origin"] in ("explicit", "inferred") for r in rows for e in r.evidence)


@pytest.mark.asyncio
async def test_embedding_failure_falls_back_to_keyword_search(db_session, workspace):
    run = await CoverageService(db_session, FakeVoyage(fail=True)).start_run(
        workspace.id, SPEC_PATH
    )
    assert run.vector_search is False


@pytest.mark.asyncio
async def test_list_specs_and_errors(db_session, workspace):
    service = CoverageService(db_session, FakeVoyage())
    specs = await service.list_specs(workspace.id)
    assert [(s.spec_ref, s.kind, s.latest_run) for s in specs] == [(SPEC_PATH, "repo", None)]
    assert specs[0].source_url == f"https://github.com/acme/w/blob/HEAD/{SPEC_PATH}"

    with pytest.raises(SpecNotFoundError):
        await service.start_run(workspace.id, "specs/999-none/spec.md")
    with pytest.raises(NoRequirementsError):
        await service.start_run(workspace.id, "backend/src/retry.py")


@pytest.mark.asyncio
async def test_notion_spec_is_listed_and_isolated_by_workspace(db_session, workspace):
    doc = Artifact(
        workspace_id=workspace.id,
        source_system=SourceSystem.notion,
        artifact_type=ArtifactType.document,
        source_artifact_id="page-1",
        title="Billing spec",
        content="FR-001: Invoices MUST be emailed",
        source_url="https://notion.so/page-1",
    )
    other = Workspace(owner_user_id="someone-else", name="Other")
    db_session.add_all([doc, other])
    await db_session.commit()

    service = CoverageService(db_session, FakeVoyage())
    refs = [s.spec_ref for s in await service.list_specs(workspace.id)]
    assert f"notion:{doc.id}" in refs
    assert await service.list_specs(other.id) == []
    with pytest.raises(SpecNotFoundError):
        await service.start_run(other.id, f"notion:{doc.id}")

    run = await service.start_run(workspace.id, f"notion:{doc.id}")
    rows = await CoverageRepository(db_session).requirements(workspace.id, run.id)
    assert [r.req_key for r in rows] == ["FR-001"]
    assert all(e["artifact_id"] != str(doc.id) for e in rows[0].evidence)
