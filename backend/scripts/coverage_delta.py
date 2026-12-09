"""Posts how a pull request changes spec coverage (specs/006), from the repository alone.

    python3 backend/scripts/coverage_delta.py --base <sha> --head <sha> [--post]

"Traced" means a requirement has an explicit link (spec 004 FR-004 rules): a task in the
spec's tasks.md names it and lists a file that exists, a commit names the spec number and the
requirement or a linked task, or code names both. It is not a verdict that the requirement is
built; that judgment needs the model and lives in the app.

Standard library only (FR-006). Repository text is only ever regex-matched, and git is always
called with an argument list, never a shell string (FR-008)."""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.coverage.links import (  # noqa: E402
    Record,
    commit_links,
    file_mention_links,
    is_intent_path,
    tasks_for,
)
from src.coverage.requirements import parse_requirements, parse_tasks, spec_number  # noqa: E402

MARKER = "<!-- contextos-coverage -->"
MAX_COMMITS = 1000
_SPEC_RE = re.compile(r"^(specs/\d{3}-[^/]+)/spec\.md$")
_KEY_PATTERN = r"(FR|REQ)-[0-9]+"
NOTE = (
    "_**Traced** means an explicit link exists: a task that lists an existing file, a commit "
    "naming the spec and requirement, or code naming both. It does not mean the requirement "
    "is verified as built; run coverage in ContextOS for that._"
)


def _git(cwd: str | None, *args: str, ok_codes: tuple[int, ...] = (0,)) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if result.returncode not in ok_codes:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout


@dataclass
class Traced:
    title: str
    path: str
    total: int
    keys: set[str]
    lines: dict[str, int] = field(default_factory=dict)


def _commits(rev: str, cwd: str | None) -> list[Record]:
    raw = _git(cwd, "log", rev, f"-n{MAX_COMMITS}", "--format=%H%x1f%s%x1f%b%x1e")
    records = []
    for entry in raw.split("\x1e"):
        parts = entry.strip("\n").split("\x1f")
        if len(parts) == 3:
            records.append(Record(parts[0], "commit", None, parts[1], parts[2]))
    return records


def _mentioning_files(rev: str, cwd: str | None) -> list[Record]:
    out = _git(cwd, "grep", "-l", "-E", _KEY_PATTERN, rev, "--", ".", ok_codes=(0, 1))
    paths = [line.split(":", 1)[1] for line in out.splitlines() if ":" in line]
    return [
        Record(p, "source_file", p, p, _git(cwd, "show", f"{rev}:{p}"))
        for p in paths
        if not is_intent_path(p)
    ]


def traced_at(rev: str, cwd: str | None = None) -> dict[str, Traced]:
    """FR-001/FR-002: every spec at `rev` and which of its requirements are traced."""
    files = set(_git(cwd, "ls-tree", "-r", "--name-only", rev).splitlines())
    commits = _commits(rev, cwd)
    mentions = _mentioning_files(rev, cwd)
    result = {}
    for path in sorted(f for f in files if _SPEC_RE.match(f)):
        folder = _SPEC_RE.match(path).group(1)
        text = _git(cwd, "show", f"{rev}:{path}")
        requirements = parse_requirements(text)
        if not requirements:
            continue
        tasks_path = f"{folder}/tasks.md"
        tasks = parse_tasks(_git(cwd, "show", f"{rev}:{tasks_path}")) if tasks_path in files else []
        number = spec_number(path)
        keys = set()
        for requirement in requirements:
            linked = tasks_for(requirement, tasks)
            listed = any(
                p in files and not is_intent_path(p) for task in linked for p in task.paths
            )
            task_ids = {task.task_id for task in linked}
            if (
                listed
                or commit_links(requirement, number, task_ids, commits)
                or file_mention_links(requirement, number, mentions)
            ):
                keys.add(requirement.key)
        heading = next((ln for ln in text.splitlines() if ln.startswith("# ")), "")
        title = heading.removeprefix("# ").removeprefix("Feature Specification: ").strip()
        result[folder] = Traced(
            title or folder,
            path,
            len(requirements),
            keys,
            {r.key: r.line for r in requirements},
        )
    return result


@dataclass
class SpecDelta:
    folder: str
    title: str
    path: str
    before: int | None  # None: the spec is new in this PR
    after: int
    total: int
    gained: list[str]
    lost: list[str]
    lines: dict[str, int]


def _key_order(key: str) -> tuple[str, int]:
    prefix, _, number = key.partition("-")
    return prefix, int(number) if number.isdigit() else 0


def deltas(base: dict[str, Traced], head: dict[str, Traced]) -> list[SpecDelta]:
    """Specs whose traced set changed, or that are new (FR-003)."""
    changes = []
    for folder, now in head.items():
        then = base.get(folder)
        before_keys = then.keys if then else set()
        if then is not None and before_keys == now.keys:
            continue
        changes.append(
            SpecDelta(
                folder,
                now.title,
                now.path,
                len(before_keys) if then else None,
                len(now.keys),
                now.total,
                sorted(now.keys - before_keys, key=_key_order),
                sorted(before_keys - now.keys, key=_key_order),
                now.lines,
            )
        )
    return changes


def render(changes: list[SpecDelta], repo: str, head_sha: str) -> str:
    """FR-003/FR-004."""
    if not changes:
        return f"{MARKER}\n### Spec coverage\n\nNo change to traced requirements in this PR.\n"

    def link(delta: SpecDelta, key: str) -> str:
        line = delta.lines.get(key)
        anchor = f"#L{line}" if line else ""
        return f"[{key}](https://github.com/{repo}/blob/{head_sha}/{delta.path}{anchor})"

    rows = []
    for d in changes:
        number = d.folder.split("/")[-1][:3]
        before = "new" if d.before is None else str(d.before)
        moves = [f"+{link(d, k)}" for k in d.gained] + [f"−{link(d, k)}" for k in d.lost]
        rows.append(
            f"| {number} · {d.title} | {before} → **{d.after}** of {d.total} | {', '.join(moves)} |"
        )
    return "\n".join(
        [
            MARKER,
            "### Spec coverage",
            "",
            "| Spec | Traced requirements | Change |",
            "|---|---|---|",
            *rows,
            "",
            NOTE,
            "",
        ]
    )


Request = Callable[[str, str, dict | None], object]


def _github_request(token: str) -> Request:
    def call(method: str, url: str, payload: dict | None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", f"Bearer {token}")
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.loads(response.read() or b"null")

    return call


def upsert_comment(request: Request, repo: str, pr: int, body: str, changed: bool) -> str:
    """FR-005: one marked comment per PR, updated in place; nothing new when nothing changed."""
    api = f"https://api.github.com/repos/{repo}"
    comments = request("GET", f"{api}/issues/{pr}/comments?per_page=100", None) or []
    existing = next((c for c in comments if MARKER in (c.get("body") or "")), None)
    if existing is not None:
        request("PATCH", f"{api}/issues/comments/{existing['id']}", {"body": body})
        return "updated"
    if not changed:
        return "skipped"
    request("POST", f"{api}/issues/{pr}/comments", {"body": body})
    return "created"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--post", action="store_true", help="comment on the pull request")
    args = parser.parse_args(argv)

    merge_base = _git(None, "merge-base", args.base, args.head).strip()
    changes = deltas(traced_at(merge_base), traced_at(args.head))
    repo = os.environ.get("GITHUB_REPOSITORY", "owner/repo")
    body = render(changes, repo, args.head)
    print(body)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as handle:
            handle.write(body.replace(MARKER, "") + "\n")

    if args.post:
        with open(os.environ["GITHUB_EVENT_PATH"]) as event:
            pr = json.load(event)["pull_request"]["number"]
        try:
            outcome = upsert_comment(
                _github_request(os.environ["GITHUB_TOKEN"]), repo, pr, body, bool(changes)
            )
            print(f"comment {outcome}")
        except urllib.error.HTTPError as exc:
            # A fork's token can't write comments (FR-007): the job summary still has it.
            print(f"::warning::could not post the comment (HTTP {exc.code}); see the job summary")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
