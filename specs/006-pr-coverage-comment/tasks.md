# Tasks: Coverage Delta Comment on Pull Requests

- [x] T001 [US1] Tests for traced sets and deltas on a throwaway git repo (FR-001, FR-002, FR-003, FR-005) in `backend/tests/unit/test_coverage_delta.py`
- [x] T002 [US1] Read revisions with git argument lists and compute traced sets (FR-001, FR-002, FR-008) in `backend/scripts/coverage_delta.py`
- [x] T003 [US1] Render the comment with the traced-not-verified note (FR-003, FR-004) in `backend/scripts/coverage_delta.py`
- [x] T004 [US1] Upsert one marked comment, skip when nothing changed, always write the job summary (FR-005, FR-006, FR-007) in `backend/scripts/coverage_delta.py`
- [x] T005 [US1] Workflow (FR-006) in `.github/workflows/coverage-comment.yml`
