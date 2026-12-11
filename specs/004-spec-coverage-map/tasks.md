# Tasks: Spec Coverage Map v1

**Input**: `specs/004-spec-coverage-map/spec.md`, `plan.md`, `docs/decisions/ADR-010-spec-coverage-map.md`

Each task names the requirement keys it serves and the files it touches, so the coverage map can trace this spec once it is built (FR-004). Tests are written before the code they cover.

## Phase 1 — Parsing (PR: requirement extraction)

- [ ] T001 [US1] Tests for requirement parsing, keyed and MUST/SHALL fallback, duplicates, line numbers (FR-002) in `backend/tests/unit/test_coverage_requirements.py`
- [ ] T002 [US1] Implement `parse_requirements` in `backend/src/coverage/requirements.py` (FR-002)
- [ ] T003 [US1] Tests and implementation for rebuilding spec text from overlapping chunks (FR-003) in `backend/src/coverage/requirements.py`
- [ ] T004 [US1] Tests and implementation for parsing `tasks.md` (task id, checked, requirement keys, backticked paths) and spec numbers (FR-004, FR-014) in `backend/src/coverage/requirements.py`

## Phase 2 — Storage and explicit links (PR: coverage store)

- [ ] T005 [US1] Explicit link rules with tests (FR-004) in `backend/src/coverage/links.py` and `backend/tests/unit/test_coverage_links.py`
- [ ] T006 [US1] Models `CoverageRun`, `RequirementCoverage` (FR-012, FR-013) in `backend/src/models/coverage.py`
- [ ] T007 [US1] Migration with RLS enabled (FR-012, FR-013) in `backend/alembic/versions/b4c8e1f20a11_coverage_tables.py`
- [ ] T008 [US1] Repository, workspace-scoped (FR-013) in `backend/src/repositories/coverage_repository.py`
- [ ] T009 [US1] [US3] `CoverageService.list_specs` and `start_run`: specs list, rebuild, parse, explicit evidence, inferred retrieval excluding the spec folder (FR-001, FR-003, FR-004, FR-005) in `backend/src/services/coverage_svc.py`

## Phase 3 — Judging and API (PR: coverage judge)

- [ ] T010 [US1] `judge_requirement` with its own system prompt and escaped requirement block (FR-006, FR-009) in `backend/src/llm/groq_client.py`
- [ ] T011 [US1] Reply parsing and citation validation, done/partial without valid citation becomes needs_human (FR-006, FR-007, FR-008) in `backend/src/services/coverage_svc.py`
- [ ] T012 [US2] Time-boxed `work` step; rate-limit leaves pending (FR-010, FR-011) in `backend/src/services/coverage_svc.py`
- [ ] T013 [US1] [US2] API routes (FR-001, FR-010, FR-012) in `backend/src/api/coverage.py`, registered in `backend/src/main.py`
- [ ] T014 [US1] [US2] Integration test of the whole flow with fake model and fake embeddings in `backend/tests/integration/test_coverage_flow.py`

## Phase 4 — UI (PR: coverage page)

- [ ] T015 [US1] [US2] Coverage client in `frontend/src/lib/api.ts` (FR-010, FR-012)
- [ ] T016 [US1] [US2] Coverage page: spec picker, progress, status chips, evidence with origin labels, task claims (FR-010, FR-014) in `frontend/src/app/coverage/page.tsx`
- [ ] T017 [US1] Page test in `frontend/src/app/coverage/__tests__/page.test.tsx` and nav link in `frontend/src/components/ctx/shell.tsx`

## Phase 5 — Eval (PR: coverage eval)

- [ ] T018 Eval labels for specs 001–003 (FR-016) in `specs/004-spec-coverage-map/eval-labels.md`
- [ ] T019 Agreement script (FR-016) in `backend/scripts/coverage_eval.py` with tests in `backend/tests/unit/test_coverage_eval.py`
- [ ] T020 (OWNER) Confirm or correct the draft labels, run the eval against a workspace with this repo ingested, record results in `specs/004-spec-coverage-map/validation.md` (SC-001, SC-002)
