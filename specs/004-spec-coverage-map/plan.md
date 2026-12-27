# Implementation Plan: Spec Coverage Map v1

**Branch**: `004-spec-coverage-map` | **Date**: 2026-12-09 | **Spec**: `specs/004-spec-coverage-map/spec.md` | **ADR**: `docs/decisions/ADR-010-spec-coverage-map.md`

## Summary

Run the trace-a-doc workflow over every requirement in a spec, store the result, and show it on a new Coverage page. Pure parsing and linking live in a small stdlib-only package so the GitHub Action in spec 006 can reuse them without the web app.

## Technical Context

Unchanged stack (ADR-001, ADR-002): Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, Postgres + pgvector; Next.js App Router frontend. Model: Groq `llama-3.3-70b-versatile`. Embeddings: Voyage. No new dependency (FR-015).

## Constitution Check

| Principle | How this plan keeps it |
|---|---|
| I. Evidence-backed | Citations validated against the evidence sent; done/partial without one becomes needs_human (FR-007) |
| II. Deterministic first | Explicit links from tasks, paths, spec number + key before retrieval; every item labeled (FR-004, FR-005) |
| III. Untrusted content | Requirement text and evidence go through the ADR-008 escaping path (FR-009) |
| IV. Spec-driven | This spec, plan and tasks precede code; tasks name FR keys and paths so the feature can trace itself |
| V. Narrowest scope | Spec Kit markdown first; Notion is P3; no Jira; no drift (that is spec 005) |
| VI. Workspace isolation | Every new table and query carries `workspace_id` (FR-013) |

## Project Structure

```
backend/src/coverage/__init__.py
backend/src/coverage/requirements.py   # stdlib only: requirements, tasks, spec number, chunk reassembly
backend/src/coverage/links.py          # stdlib only: explicit link rules over plain records
backend/src/models/coverage.py         # CoverageRun, RequirementCoverage
backend/alembic/versions/b4c8e1f20a11_coverage_tables.py
backend/src/repositories/coverage_repository.py
backend/src/services/coverage_svc.py   # list specs, start run, work step, get run
backend/src/llm/groq_client.py         # + judge_requirement (separate system prompt)
backend/src/api/coverage.py            # /coverage/specs, /coverage/runs, /coverage/runs/{id}, /work
backend/scripts/coverage_eval.py       # FR-016 agreement report
frontend/src/app/coverage/page.tsx
frontend/src/lib/api.ts                # + coverage client
specs/004-spec-coverage-map/eval-labels.md
```

## API contract

- `GET /coverage/specs` → `[{spec_ref, title, source_url, kind: "repo"|"notion", latest_run: RunSummary|null}]`
- `POST /coverage/runs {spec_ref}` → `Run` (201). 404 `spec_not_found`; 422 `no_requirements`.
- `GET /coverage/runs/{run_id}` → `Run`
- `POST /coverage/runs/{run_id}/work` → `Run` after one time-boxed step.
- `Run` = `{run_id, spec_ref, spec_title, status: "running"|"complete", total, judged, counts: {done, partial, missing, needs_human}, vector_search: bool, requirements: [Requirement]}`
- `Requirement` = `{key, text, line, status, reason, evidence: [{artifact_id, title, source_url, artifact_type, origin, why}], task_claims: [{task_id, done}]}`

`spec_ref` is the repository path (for example `specs/003-reliability-hardening/spec.md`) or `notion:<artifact uuid>`.

## Step-wise flow

1. `POST /coverage/runs`: rebuild spec text (FR-003), parse requirements (FR-002), compute explicit evidence and task claims (FR-004, FR-014), batch-embed requirement texts once, store retrieval hits as inferred evidence (FR-005), store every requirement as `pending`. No model call.
2. `POST /work`: for each pending requirement until the budget is spent, call the judge, validate citations (FR-007, FR-008), store. A rate-limit error stops the step and leaves the rest pending (FR-011).
3. When none are pending, the run is `complete`.

## Risks

- Groq tokens-per-minute on the free tier: evidence snippets are capped at 1,200 characters and 8 items per requirement.
- The 200-file ingestion cap (feature 001) can leave a spec's `tasks.md` out of the workspace in large repos; the explicit tier then finds nothing and retrieval carries the requirement.
