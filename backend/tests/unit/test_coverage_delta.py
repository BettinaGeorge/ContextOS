"""specs/006: traced sets and deltas computed from a throwaway git repository."""

import subprocess
from pathlib import Path

import pytest

from scripts.coverage_delta import MARKER, NOTE, deltas, render, traced_at, upsert_comment

SPEC = """# Feature Specification: Retry jobs

- **FR-001**: System MUST retry failed jobs.
- **FR-002**: System MUST export reports.
- **FR-003**: System MUST email a summary.
"""
TASKS = """- [x] T001 Retry (FR-001) in `src/retry.py`
- [ ] T002 Export (FR-002) in `src/export.py`
- [ ] T003 Email (FR-003) in `src/email.py`
"""


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout.strip()


def commit(repo: Path, message: str, files: dict[str, str]) -> str:
    for path, content in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(content)
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    base = commit(
        tmp_path,
        "Initial",
        {
            "specs/003-retry/spec.md": SPEC,
            "specs/003-retry/tasks.md": TASKS,
            "src/retry.py": "def retry(): ...",
        },
    )
    return tmp_path, base


def test_traced_from_task_listed_file_only(repo):
    path, base = repo
    traced = traced_at(base, cwd=str(path))
    assert traced["specs/003-retry"].keys == {"FR-001"}
    assert traced["specs/003-retry"].total == 3
    assert traced["specs/003-retry"].title == "Retry jobs"


def test_pr_adds_a_listed_file_and_a_commit_naming_a_task(repo):
    path, base = repo
    commit(path, "Export reports", {"src/export.py": "def export(): ..."})
    head = commit(path, "Email summary (003 T003)", {"src/other.py": "x = 1"})
    changes = deltas(traced_at(base, str(path)), traced_at(head, str(path)))
    assert len(changes) == 1
    change = changes[0]
    assert (change.before, change.after, change.gained, change.lost) == (
        1,
        3,
        ["FR-002", "FR-003"],
        [],
    )


def test_code_naming_spec_and_key_counts_but_prose_does_not(repo):
    path, base = repo
    head = commit(
        path,
        "Notes",
        {"README.md": "spec 003 FR-002 is done", "src/e.py": "# spec 003 FR-003: email"},
    )
    changes = deltas(traced_at(base, str(path)), traced_at(head, str(path)))
    assert changes[0].gained == ["FR-003"]


def test_new_spec_folder_and_no_change(repo):
    path, base = repo
    assert deltas(traced_at(base, str(path)), traced_at(base, str(path))) == []
    head = commit(path, "New spec", {"specs/004-x/spec.md": "- **FR-001**: It MUST work."})
    changes = deltas(traced_at(base, str(path)), traced_at(head, str(path)))
    assert [(c.folder, c.before, c.after, c.total) for c in changes] == [
        ("specs/004-x", None, 0, 1)
    ]


def test_hostile_commit_message_is_just_text(repo):
    path, base = repo
    head = commit(path, "$(rm -rf /) `touch pwned` (003 T002)", {"src/export.py": "y = 2"})
    traced_at(head, str(path))
    assert not (path / "pwned").exists()


def test_render_links_each_requirement_line_and_explains_traced(repo):
    path, base = repo
    head = commit(path, "Export", {"src/export.py": "x"})
    body = render(deltas(traced_at(base, str(path)), traced_at(head, str(path))), "o/r", head)
    assert body.startswith(MARKER)
    assert "| 003 · Retry jobs | 1 → **2** of 3 |" in body
    assert f"+[FR-002](https://github.com/o/r/blob/{head}/specs/003-retry/spec.md#L4)" in body
    assert NOTE in body
    assert "No change" in render([], "o/r", head)


class FakeGitHub:
    def __init__(self, comments):
        self.comments = comments
        self.calls = []

    def __call__(self, method, url, payload):
        self.calls.append((method, url.rsplit("/", 2)[-2:], payload))
        return self.comments if method == "GET" else {}


def test_upsert_updates_the_marked_comment_in_place():
    fake = FakeGitHub([{"id": 1, "body": "hi"}, {"id": 7, "body": f"{MARKER} old"}])
    assert upsert_comment(fake, "o/r", 5, "new", changed=False) == "updated"
    assert fake.calls[-1][0] == "PATCH" and fake.calls[-1][1] == ["comments", "7"]


def test_upsert_creates_only_when_something_changed():
    assert upsert_comment(FakeGitHub([]), "o/r", 5, "b", changed=False) == "skipped"
    fake = FakeGitHub([])
    assert upsert_comment(fake, "o/r", 5, "b", changed=True) == "created"
    assert fake.calls[-1][0] == "POST"
