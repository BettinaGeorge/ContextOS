"""CI guard: the master spec must know about every new feature spec and ADR.

A new `specs/NNN-name/` folder passes when docs/prd.md or docs/roadmap.md mentions NNN. A new
ADR passes when the PRD, the roadmap or any spec mentions it. Otherwise the PR description must
say "Scope: no change". Checked against the PR's resulting tree, so a stack where the PRD
change sits in an earlier PR still passes.

    python3 scripts/docs/scope_guard.py <base-ref>   # PR body read from $GITHUB_EVENT_PATH

Constitution: scope changes are explicit decisions recorded in docs/prd.md. Standard library."""

import json
import os
import re
import subprocess
import sys

MASTER_SPEC = ("docs/prd.md", "docs/roadmap.md")
OPT_OUT = "scope: no change"
_SPEC_FOLDER_RE = re.compile(r"^specs/(\d{3}-[^/]+)/")
_ADR_RE = re.compile(r"^docs/decisions/ADR-\d+[^/]*\.md$")


def unrecorded(
    changes: list[tuple[str, str]], existing_spec_folders: set[str], master: str, references: str
) -> list[str]:
    """changes: (status, path) from `git diff --name-status`. master: PRD + roadmap text.
    references: master plus every spec document. Returns what the master spec doesn't know."""
    missing = []
    seen = set(existing_spec_folders)
    for status, path in changes:
        if not status.startswith("A"):
            continue
        folder = _SPEC_FOLDER_RE.match(path)
        if folder and folder.group(1) not in seen:
            seen.add(folder.group(1))
            number = folder.group(1)[:3]
            if not re.search(rf"(?<![\w.]){number}(?![\w.])", master):
                missing.append(f"spec folder specs/{folder.group(1)}/ (no mention of {number})")
        elif _ADR_RE.match(path):
            adr = re.match(r"docs/decisions/(ADR-\d+)", path).group(1)
            if adr not in references:
                missing.append(f"{path} (not referenced by the PRD, roadmap or any spec)")
    return missing


def verdict(changes, existing_spec_folders, body: str, master: str, references: str):
    missing = unrecorded(changes, set(existing_spec_folders), master, references)
    if not missing:
        return True, "every new spec and ADR is recorded in the master spec"
    if OPT_OUT in body.lower():
        return True, "author declared 'Scope: no change' for: " + "; ".join(missing)
    return False, (
        "The master spec doesn't know about: " + "; ".join(missing) + ". Record the scope "
        "decision in docs/prd.md or docs/roadmap.md (or reference the ADR from a spec), or "
        "add 'Scope: no change' to the PR description."
    )


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def main(argv: list[str]) -> int:
    base = argv[0]
    changes = [
        tuple(line.split("\t")[:2])
        for line in _git("diff", "--name-status", f"{base}...HEAD").splitlines()
        if line
    ]
    existing = {
        m.group(1)
        for line in _git("ls-tree", "-r", "--name-only", base, "specs").splitlines()
        if (m := _SPEC_FOLDER_RE.match(line))
    }
    body = ""
    if path := os.environ.get("GITHUB_EVENT_PATH"):
        with open(path) as event:
            body = (json.load(event).get("pull_request") or {}).get("body") or ""
    master = "".join(open(p).read() for p in MASTER_SPEC if os.path.exists(p))
    spec_docs = subprocess.run(
        ["git", "ls-files", "specs/*.md"], check=True, capture_output=True, text=True
    ).stdout.split()
    references = master + "".join(open(p).read() for p in spec_docs)
    ok, message = verdict(changes, existing, body, master, references)
    print(("OK: " if ok else "FAIL: ") + message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
