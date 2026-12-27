from src.coverage.links import (
    Record,
    base_path,
    best_chunks,
    commit_links,
    file_mention_links,
    in_folder,
    tasks_for,
)
from src.coverage.requirements import Requirement, Task

REQ = Requirement(key="FR-007", text="System MUST retry failed ingestion jobs with backoff", line=9)


def commit(aid, title, text=""):
    return Record(aid, "commit", None, title, text)


def test_tasks_for_matches_key_exactly():
    tasks = [
        Task("T010", True, "x", ("FR-007",), ("a.py",)),
        Task("T011", False, "y", ("FR-070",), ()),
    ]
    assert [t.task_id for t in tasks_for(REQ, tasks)] == ["T010"]


def test_commit_needs_spec_number_and_key():
    records = [
        commit("c1", "Retry jobs (003 FR-007)"),
        commit("c2", "Retry jobs FR-007"),  # no spec number: ambiguous
        commit("c3", "Spec 004 FR-007 parser"),  # other spec
    ]
    links = commit_links(REQ, "003", set(), records)
    assert [link.artifact_id for link in links] == ["c1"]
    assert links[0].why == "names spec 003 and FR-007"


def test_commit_linked_through_task_range():
    records = [commit("c1", "Ranked search and fusion (003 US3, T031-T032)")]
    links = commit_links(REQ, "003", {"T032"}, records)
    assert links[0].why == "names spec 003 and task T032"
    assert commit_links(REQ, "003", {"T040"}, records) == []


def test_spec_number_must_be_a_standalone_token():
    records = [commit("c1", "Bump to v1.003 FR-007"), commit("c2", "fix #10035 FR-007")]
    assert commit_links(REQ, "003", set(), records) == []


def test_spec_number_inside_a_range_does_not_count():
    records = [
        commit("c1", "Labels for specs 001–003, see FR-007"),
        commit("c2", "Specs 001 - 003 FR-007"),
        commit("c3", "003: validation notes for FR-007"),
    ]
    assert [link.artifact_id for link in commit_links(REQ, "001", set(), records)] == []
    assert [link.artifact_id for link in commit_links(REQ, "003", set(), records)] == ["c3"]


def test_pull_requests_count_files_do_not():
    records = [
        Record("p1", "pull_request", None, "Reliability (003)", "Implements FR-007"),
        Record("f1", "source_file", "a.py", "a.py", "003 FR-007"),
    ]
    assert [link.artifact_id for link in commit_links(REQ, "003", set(), records)] == ["p1"]


def test_no_spec_number_means_no_explicit_links():
    assert commit_links(REQ, None, {"T001"}, [commit("c1", "003 FR-007")]) == []
    assert file_mention_links(REQ, None, []) == []


def test_file_mentions_need_both_tokens():
    records = [
        Record("f1", "source_file", "a.py", "a.py", "# spec 003 FR-007: bounded retries"),
        Record("f2", "source_file", "b.py", "b.py", "# FR-007 (Principle I)"),
    ]
    assert [link.artifact_id for link in file_mention_links(REQ, "003", records)] == ["f1"]


def test_base_path_and_folder():
    assert base_path("backend/src/main.py#chunk2") == "backend/src/main.py"
    assert base_path("README.md") == "README.md"
    assert in_folder("specs/003-x/tasks.md", "specs/003-x/")
    assert not in_folder("specs/0030-x/tasks.md", "specs/003-x/")
    assert not in_folder(None, "specs/003-x/")


def test_best_chunks_prefers_overlapping_words():
    records = [
        Record("a0", "source_file", "job.py", "job.py (imports)", "import os"),
        Record("a1", "source_file", "job.py", "job.py (retry)", "def retry(job): backoff failed"),
        Record("a2", "source_file", "job.py", "job.py (claim)", "def claim(job): ingestion"),
        Record("b0", "source_file", "x.py", "x.py", "unrelated"),
    ]
    chosen = [r.artifact_id for r in best_chunks(REQ, records, per_path=2)]
    assert chosen == ["a1", "a2", "b0"]
