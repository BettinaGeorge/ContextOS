from src.coverage.drift import DELETED, new_in_spec, requirement_drift
from src.coverage.requirements import Requirement

CITED = {
    "artifact_id": "a1",
    "title": "jobs.py",
    "source_url": "u1",
    "cited": True,
    "checksum": "c1",
}
UNCITED = {
    "artifact_id": "a2",
    "title": "x.py",
    "source_url": "u2",
    "cited": False,
    "checksum": "c2",
}


def test_no_drift():
    assert requirement_drift("done", "Retry jobs", "Retry  jobs", [CITED], {"a1": "c1"}) is None


def test_code_changed_names_the_artifact():
    drift = requirement_drift("done", "t", "t", [CITED], {"a1": "c9"})
    assert drift.kind == "code_changed"
    assert drift.detail == "1 cited item changed after this was verified."
    assert [(c.title, c.removed) for c in drift.changed] == [("jobs.py", False)]


def test_deleted_artifact_counts_as_removed():
    drift = requirement_drift("partial", "t", "t", [CITED], {})
    assert drift.kind == "code_changed" and drift.changed[0].removed


def test_uncited_evidence_changes_are_ignored():
    assert requirement_drift("done", "t", "t", [CITED, UNCITED], {"a1": "c1", "a2": "zz"}) is None


def test_missing_requirements_have_no_code_drift():
    assert requirement_drift("missing", "t", "t", [CITED], {"a1": "zz"}) is None


def test_spec_text_change_and_removal_take_precedence():
    assert requirement_drift("done", "old", "new", [CITED], {"a1": "zz"}).kind == "spec_changed"
    assert requirement_drift("done", "t", None, [CITED], {}).kind == "removed_from_spec"


def test_runs_without_checksums_report_unknown_not_clean():
    legacy = {**CITED, "checksum": None}
    assert requirement_drift("done", "t", "t", [legacy], {"a1": "c1"}).kind == "code_unknown"


def test_new_in_spec():
    current = [Requirement("FR-001", "a", 1), Requirement("FR-009", "b", 9)]
    assert [r.key for r in new_in_spec({"FR-001"}, current)] == ["FR-009"]


def test_deleted_sentinel_is_distinct_from_none():
    assert DELETED is not None
