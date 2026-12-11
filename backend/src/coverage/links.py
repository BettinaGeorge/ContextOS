"""Explicit (deterministic) evidence rules for the coverage map (specs/004 FR-004, ADR-010).

Standard library only, like requirements.py. Callers pass plain records; nothing here reads
the database, so every rule is unit-testable and reusable by the spec 006 GitHub Action."""

import re
from dataclasses import dataclass

from src.coverage.requirements import Requirement, Task, expand_task_ids

_WORD_RE = re.compile(r"[a-z0-9]+")
# Text just before the second number of a range: "001–" or "001 - " (also "FR-" keys).
_RANGE_END_RE = re.compile(r"[\w][-–]$|\d\s*[-–]\s*$")
# Words that appear in nearly every requirement and say nothing about which code matches.
_STOP = {
    "system", "must", "shall", "should", "the", "and", "for", "with", "that", "this", "not",
    "are", "any", "each", "every", "user", "users", "able", "from", "into", "when", "its",
}  # fmt: skip


@dataclass(frozen=True)
class Record:
    """What the link rules need to know about one stored artifact."""

    artifact_id: str
    artifact_type: str  # "source_file" | "commit" | "pull_request" | "issue" | "document"
    path: str | None  # repository path for source files (chunk suffix removed), else None
    title: str
    text: str


@dataclass(frozen=True)
class Link:
    artifact_id: str
    why: str


def base_path(source_artifact_id: str) -> str:
    """ "backend/src/main.py#chunk2" -> "backend/src/main.py"."""
    return source_artifact_id.split("#chunk", 1)[0]


# Files that state intent (specs, decisions, READMEs, handoff notes), not implementation. A
# requirement can't be proven built by a document that describes it (specs/004 FR-005).
INTENT_FOLDERS = ("specs/", ".specify/", "docs/")
PROSE_EXTENSIONS = (".md", ".mdx", ".txt", ".rst")


def is_intent_path(path: str) -> bool:
    return path.startswith(INTENT_FOLDERS) or path.lower().endswith(PROSE_EXTENSIONS)


def in_folder(path: str | None, folder: str | None) -> bool:
    return bool(path and folder and path.startswith(folder))


def tasks_for(requirement: Requirement, tasks: list[Task]) -> list[Task]:
    """Rule (a): tasks in the spec's own tasks.md that name the requirement key."""
    return [t for t in tasks if requirement.key in t.requirement_keys]


def _mentions_spec(text: str, spec_number: str) -> bool:
    """ "(003 US3, T031)" and "003: docs" name spec 003; "v1.003", "#10035" and a range like
    "specs 001–003" do not. Ranges were a real false positive: a PR saying "specs 001–003"
    got linked to every FR-001 to FR-004 of spec 001."""
    pattern = rf"(?<![\w.]){re.escape(spec_number)}(?![\w.])(?!\s*[-–]\s*\d)"
    for match in re.finditer(pattern, text):
        if not _RANGE_END_RE.search(text[: match.start()]):
            return True
    return False


def _mentions_key(text: str, key: str) -> bool:
    return re.search(rf"\b{re.escape(key)}\b", text) is not None


def commit_links(
    requirement: Requirement,
    spec_number: str | None,
    linked_task_ids: set[str],
    records: list[Record],
) -> list[Link]:
    """Rule (c): a commit or PR that names the spec number and either the requirement key or
    one of the tasks linked to it. Without the spec number, "FR-013" or "T014" is ambiguous:
    every spec has one."""
    if spec_number is None:
        return []
    links = []
    for r in records:
        if r.artifact_type not in ("commit", "pull_request"):
            continue
        text = f"{r.title}\n{r.text}"
        if not _mentions_spec(text, spec_number):
            continue
        if _mentions_key(text, requirement.key):
            links.append(Link(r.artifact_id, f"names spec {spec_number} and {requirement.key}"))
            continue
        shared = sorted(expand_task_ids(text) & linked_task_ids)
        if shared:
            links.append(
                Link(r.artifact_id, f"names spec {spec_number} and task {', '.join(shared)}")
            )
    return links


def file_mention_links(
    requirement: Requirement, spec_number: str | None, records: list[Record]
) -> list[Link]:
    """Rule (d): source code that names both the spec number and the requirement key."""
    if spec_number is None:
        return []
    return [
        Link(r.artifact_id, f"code names spec {spec_number} and {requirement.key}")
        for r in records
        if r.artifact_type == "source_file"
        and _mentions_key(r.text, requirement.key)
        and _mentions_spec(r.text, spec_number)
    ]


def words(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if len(w) > 2 and w not in _STOP}


def best_chunks(requirement: Requirement, records: list[Record], per_path: int = 2) -> list[Record]:
    """Rule (b) helper: a task lists a whole file, but the file is stored as chunks. Keep the
    chunks that share the most words with the requirement, at most `per_path` per file."""
    wanted = words(requirement.text)
    by_path: dict[str | None, list[Record]] = {}
    for r in records:
        by_path.setdefault(r.path, []).append(r)
    chosen = []
    for chunks in by_path.values():
        ranked = sorted(chunks, key=lambda r: len(wanted & words(r.text)), reverse=True)
        chosen.extend(ranked[:per_path])
    return chosen
