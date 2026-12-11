from src.coverage.requirements import (
    expand_task_ids,
    parse_requirements,
    parse_tasks,
    rebuild_text,
    spec_folder,
    spec_number,
)

SPEC = """# Feature Specification: Demo

### Functional Requirements

- **FR-001**: System MUST allow a user to sign in.
- **FR-002**: System MUST retry failed jobs
  with backoff.
- **FR-003**: Users MUST be able to see status.
- **FR-002**: A duplicate key that must be ignored.

## Success Criteria

- **SC-001**: Not a requirement for coverage.
"""


def test_keyed_requirements_in_order_with_line_numbers():
    reqs = parse_requirements(SPEC)
    assert [r.key for r in reqs] == ["FR-001", "FR-002", "FR-003"]
    assert reqs[0].text == "System MUST allow a user to sign in."
    assert reqs[0].line == 5
    assert reqs[2].line == 8


def test_wrapped_line_joins_and_duplicate_key_keeps_first_occurrence():
    reqs = {r.key: r for r in parse_requirements(SPEC)}
    assert reqs["FR-002"].text == "System MUST retry failed jobs with backoff."


def test_success_criteria_are_not_requirements():
    assert "SC-001" not in {r.key for r in parse_requirements(SPEC)}


def test_plain_text_keys_for_notion_pages():
    text = "Intro\nFR-001: Export a CSV\nREQ-7: Keep an audit log\nnot FR-9 here"
    reqs = parse_requirements(text)
    assert [(r.key, r.text) for r in reqs] == [
        ("FR-001", "Export a CSV"),
        ("REQ-7", "Keep an audit log"),
    ]


def test_modal_fallback_only_without_keys():
    text = "- The app MUST export CSV\n- nice to have\n1. It SHALL log in\n- It must not crash"
    reqs = parse_requirements(text)
    assert [(r.key, r.line) for r in reqs] == [("R-1", 1), ("R-2", 3)]
    # Lower-case "must" is prose, not a requirement keyword.


def test_no_requirements():
    assert parse_requirements("# Just a heading\n\nSome prose.") == []


def test_spec_number_and_folder():
    assert spec_number("specs/003-reliability-hardening/spec.md") == "003"
    assert spec_number("backend/src/main.py") is None
    assert (
        spec_folder("specs/003-reliability-hardening/spec.md") == "specs/003-reliability-hardening/"
    )
    assert spec_folder("docs/prd.md") is None


def test_expand_task_ids_with_ranges():
    assert expand_task_ids("(003 US3, T031-T032)") == {"T031", "T032"}
    assert expand_task_ids("T051-054 docs and T060") == {"T051", "T052", "T053", "T054", "T060"}
    assert expand_task_ids("no tasks") == set()


def test_parse_tasks():
    text = """
- [x] T014 [P] [US1] Add `backend/tests/unit/test_evidence_escaping.py` with FR-003 patterns.
- [ ] T020 (OWNER) Record results in `specs/004/validation.md`, see FR-016 and FR-001.
- [ ] T021 Run `uv run pytest` and check https://example.com
- not a task
"""
    tasks = parse_tasks(text)
    assert [t.task_id for t in tasks] == ["T014", "T020", "T021"]
    assert tasks[0].done and not tasks[1].done
    assert tasks[0].paths == ("backend/tests/unit/test_evidence_escaping.py",)
    assert tasks[0].requirement_keys == ("FR-003",)
    assert tasks[1].requirement_keys == ("FR-016", "FR-001")
    assert tasks[2].paths == ()  # a command is not a path


def test_rebuild_text_from_overlapping_chunks():
    lines = [f"line {n}" for n in range(1, 11)]
    pieces = [
        ("https://x/spec.md#L6-L10", "\n".join(lines[5:10])),
        ("https://x/spec.md#L1-L7", "\n".join(lines[0:7])),
    ]
    assert rebuild_text(pieces) == "\n".join(lines)


def test_rebuild_text_single_unchunked_piece():
    assert rebuild_text([("https://x/spec.md", "a\nb")]) == "a\nb"


def test_rebuilt_line_numbers_match_the_source_file():
    lines = [f"l{n}" for n in range(1, 8)]
    lines[5] = "- **FR-001**: System MUST work."
    pieces = [("u#L1-L4", "\n".join(lines[0:4])), ("u#L3-L7", "\n".join(lines[2:7]))]
    assert parse_requirements(rebuild_text(pieces))[0].line == 6


def test_a_key_quoted_in_prose_is_not_the_requirement():
    text = (
        "1. **Given** a spec with lines `**FR-001**` … `**FR-005**`, **When** it runs\n"
        "- **FR-001**: System MUST list specs.\n"
    )
    reqs = parse_requirements(text)
    assert [(r.key, r.line, r.text) for r in reqs] == [("FR-001", 2, "System MUST list specs.")]
