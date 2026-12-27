# Tasks: Drift Detection

**Input**: `specs/005-drift-detection/spec.md`, `plan.md`

- [ ] T001 [US1] Tests and pure drift rules (FR-003, FR-004, FR-005, FR-006) in `backend/src/coverage/drift.py` and `backend/tests/unit/test_coverage_drift.py`
- [ ] T002 [US1] Record evidence checksums at run start (FR-001) in `backend/src/services/coverage_svc.py`
- [ ] T003 [US1] `CoverageService.drift` against current workspace data (FR-002, FR-008) in `backend/src/services/coverage_svc.py`
- [ ] T004 [US1] Drift in the run response (FR-002) in `backend/src/api/coverage.py`, tested in `backend/tests/integration/test_coverage_drift_flow.py`
- [ ] T005 [US1] Drift line and banner on the Coverage page (FR-007) in `frontend/src/app/coverage/page.tsx` and `frontend/src/lib/api.ts`, tested in `frontend/src/app/coverage/__tests__/page.test.tsx`
