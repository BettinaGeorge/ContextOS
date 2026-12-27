"""Parsing for the spec coverage map (specs/004, FR-002 to FR-004, FR-014).

Standard library only, on purpose: the GitHub Action in spec 006 runs this module straight
from a checkout, without the web app's dependencies or database."""

import re
from dataclasses import dataclass, field

# "- **FR-001**: System MUST ..." (Spec Kit) or "FR-001: ..." at line start (plain text, such
# as a Notion page). The key is upper-case letters, a dash and digits.
# Anchored at line start: prose that quotes a key ("lines `**FR-001**` … `**FR-005**`") must
# not become the requirement (found running the PR comment on this repo's spec 004).
_KEYED_BOLD_RE = re.compile(r"^\s*(?:[-*]\s+)?\*\*((?:FR|REQ)-\d+)\*\*\s*:?\s*(.*)")
_KEYED_PLAIN_RE = re.compile(r"^\s*(?:[-*]\s+)?((?:FR|REQ)-\d+)\s*:\s*(.+)")
_BULLET_RE = re.compile(r"^\s*(?:[-*]|\d+\.)\s+(.*)")
_MODAL_RE = re.compile(r"\b(MUST|SHALL)\b")

# "- [x] T014 [P] [US1] Add `backend/tests/unit/test_x.py` ..."
_TASK_RE = re.compile(r"^\s*-\s*\[([ xX])\]\s*(T\d{3,})\b(.*)")
_KEY_RE = re.compile(r"\b((?:FR|REQ)-\d+)\b")
_BACKTICK_RE = re.compile(r"`([^`\s]+)`")
# A path-looking token: has a slash or a file extension, and no spaces.
_PATHISH_RE = re.compile(r"^[\w./-]+(?:/[\w.-]+|\.[A-Za-z0-9]{1,6})$")
_SPEC_DIR_RE = re.compile(r"(?:^|/)specs/(\d{3})-[^/]+/")
_LINE_RANGE_RE = re.compile(r"#L(\d+)-L(\d+)$")
_TASK_RANGE_RE = re.compile(r"\bT(\d{3,})\s*[-–]\s*T?(\d{3,})\b")
_TASK_ID_RE = re.compile(r"\bT(\d{3,})\b")


@dataclass(frozen=True)
class Requirement:
    key: str
    text: str
    line: int


@dataclass(frozen=True)
class Task:
    task_id: str
    done: bool
    text: str
    requirement_keys: tuple[str, ...] = field(default_factory=tuple)
    paths: tuple[str, ...] = field(default_factory=tuple)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("**", "")).strip()


def parse_requirements(text: str) -> list[Requirement]:
    """Keyed requirement lines win (FR-002). Only a spec with no keyed lines falls back to
    bullet lines containing MUST or SHALL, keyed R-1, R-2, ... in order. A repeated key keeps
    its first occurrence."""
    lines = text.splitlines()
    keyed: dict[str, Requirement] = {}
    for number, line in enumerate(lines, start=1):
        match = _KEYED_BOLD_RE.match(line) or _KEYED_PLAIN_RE.match(line)
        if match is None:
            continue
        key, body = match.group(1), match.group(2)
        # A wrapped requirement continues on indented lines that don't start a new bullet.
        for following in lines[number:]:
            if not following[:1].isspace() or not following.strip() or _BULLET_RE.match(following):
                break
            body += " " + following.strip()
        body = _clean(body)
        if body and key not in keyed:
            keyed[key] = Requirement(key=key, text=body, line=number)
    if keyed:
        return list(keyed.values())

    fallback = []
    for number, line in enumerate(text.splitlines(), start=1):
        bullet = _BULLET_RE.match(line)
        if bullet and _MODAL_RE.search(bullet.group(1)):
            fallback.append(
                Requirement(key=f"R-{len(fallback) + 1}", text=_clean(bullet.group(1)), line=number)
            )
    return fallback


def spec_number(path: str) -> str | None:
    """ "specs/003-reliability-hardening/spec.md" -> "003"."""
    match = _SPEC_DIR_RE.search("/" + path.lstrip("/"))
    return match.group(1) if match else None


def spec_folder(path: str) -> str | None:
    """ "specs/003-reliability-hardening/spec.md" -> "specs/003-reliability-hardening/"."""
    if "/" not in path:
        return None
    folder = path.rsplit("/", 1)[0] + "/"
    return folder if spec_number(path) else None


def expand_task_ids(text: str) -> set[str]:
    """Task IDs mentioned in free text, with ranges expanded: "T031-T032" or "T031-032"
    -> {"T031", "T032"}. Ranges longer than 200 are ignored as noise."""
    ids: set[str] = set()
    for start, end in _TASK_RANGE_RE.findall(text):
        width = len(start)
        a, b = int(start), int(end)
        if a <= b and b - a <= 200:
            ids.update(f"T{n:0{width}d}" for n in range(a, b + 1))
    ids.update(f"T{n}" for n in _TASK_ID_RE.findall(text))
    return ids


def parse_tasks(text: str) -> list[Task]:
    """Checkbox tasks from a Spec Kit tasks.md (FR-004, FR-014)."""
    tasks = []
    for line in text.splitlines():
        match = _TASK_RE.match(line)
        if match is None:
            continue
        box, task_id, rest = match.groups()
        paths = tuple(
            dict.fromkeys(
                token.rstrip(".,:;)")
                for token in _BACKTICK_RE.findall(rest)
                if _PATHISH_RE.match(token.rstrip(".,:;)")) and not token.startswith("http")
            )
        )
        tasks.append(
            Task(
                task_id=task_id,
                done=box.lower() == "x",
                text=_clean(rest),
                requirement_keys=tuple(dict.fromkeys(_KEY_RE.findall(rest))),
                paths=paths,
            )
        )
    return tasks


def rebuild_text(pieces: list[tuple[str, str]]) -> str:
    """Rebuilds a file from its stored chunks (FR-003). Each piece is (source_url, text), and
    a chunk's URL ends in "#L<start>-L<end>". Chunks overlap, so each line is placed at its own
    line number rather than concatenated. A single unchunked piece is returned as is."""
    placed: dict[int, str] = {}
    unranged: list[str] = []
    for url, text in pieces:
        match = _LINE_RANGE_RE.search(url)
        if match is None:
            unranged.append(text)
            continue
        start = int(match.group(1))
        for offset, line in enumerate(text.split("\n")):
            placed.setdefault(start + offset, line)
    if not placed:
        return "\n".join(unranged)
    last = max(placed)
    return "\n".join(placed.get(n, "") for n in range(1, last + 1))
