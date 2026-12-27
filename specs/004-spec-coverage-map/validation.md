# Validation: Spec Coverage Map v1

**Run:** 2026-12-10, overnight, by Claude, against a scratch local database. **Not yet validated on the live site** (T020 is the owner's).

## Setup

- **Data:** this repository's GitHub `main` (commit `d25e262`) ingested into a scratch Postgres (`contextos_night_demo`): 1,085 pieces, using the spec-files-first ingest from PR "Ingest Spec Kit spec and task files before the 200-file cap".
- **Retrieval:** keyword only. The Voyage key in `backend/.env` was rejected ("Provided API key is invalid"), so no embeddings exist in this database. Production uses keyword + vector search, so these numbers are a lower bound on retrieval quality.
- **Model:** Groq `openai/gpt-oss-120b`, `reasoning_effort="low"`, temperature 0 (the Llama 3.3 model was retired; see ADR-002 addendum).
- **Code:** the 004 stack through the real-run fixes PR. Runs were made before the "keys only at line start" parser fix, which does not affect specs 001–003 (their keys are all at line start).
- **Labels:** `eval-labels.md`, drafted by Claude. Spec 002 and 003 labels were committed before those runs (see the label commit's author date); spec 001 labels were written after seeing a spec 001 run.

## Results

| Spec | Requirements | Agree with labels | Time |
|---|---|---|---|
| 001 · Trace a doc to code | 17 | 10 (59%) | 242 s |
| 002 · OAuth + dashboard (not on main) | 9 | 7 (78%) | 57 s |
| 003 · Reliability hardening | 27 | 16 (59%) | 454 s |
| **Total** | **53** | **33 (62%)** | |

| Success criterion | Result |
|---|---|
| SC-001: ≥ 80% agreement with labels | ❌ 62% (keyword-only retrieval, draft labels) |
| SC-002: zero done/partial without a valid citation | ✅ 0 of 53 |
| SC-003: 27 requirements complete in ≤ 200 s steps on the live site | ⏳ not run live; locally 27 requirements took 454 s across throttled steps (Groq free tier: 8,000 tokens/minute) |
| SC-004: a lead reads a spec's coverage in under a minute | ⏳ needs the owner on the live UI |

**What went right:** spec 002's OAuth work is not on `main`, and the map said so: 6 of its 9 requirements were reported missing, none were invented. Every "done" cites real code or tests (for example `RetrievalService`, `test_two_workers_claim_every_job_exactly_once`).

**What went wrong:** most disagreements are `done → missing` or `done → partial`: the code exists but keyword search did not surface it among the evidence. Vector search should close part of this gap and must be measured before calling SC-001 failed or met. Two `needs_human → done` cases (003 FR-026, FR-027) were judged from commit messages that describe the work, which is evidence of intent more than implementation.

## Disagreements

| Spec | Key | Label | Map said | Map's reason |
|---|---|---|---|---|
| 001 | FR-001 | done | partial | The frontend code shows a sign‑in page and a function that creates a workspace after a user is authenticated , but there is no evidence that the syste… |
| 001 | FR-002 | done | missing | The provided evidence shows code for creating workspaces and connecting sources, including a test that creates both a GitHub and a Notion connector fo… |
| 001 | FR-003 | done | partial | The evidence shows that Notion connectors can be created (e.g., the integration test creates a Notion connector ) and that a Connectors page with Noti… |
| 001 | FR-005 | done | partial | The code includes a NotionConnector that is described as ingesting each selected page’s content () and a frontend triggerIngest function that initiate… |
| 001 | FR-006 | done | missing | The provided evidence only defines an abstract normalize_artifact method and shows connector scaffolding, but does not include concrete implementation… |
| 001 | FR-009 | done | missing | The provided evidence only shows a system prompt for answer generation and a test for handling hallucinated citations, but there is no evidence of fun… |
| 001 | FR-016 | done | partial | The repository code encrypts the access token before persisting it (), but there is no evidence showing that the token is prevented from being logged … |
| 002 | FR-005 | missing | partial | The evidence shows that the frontend now lists connectors for a workspace and displays ingestion status (e.g., PR redesign mentions “Home now lists th… |
| 002 | FR-009 | needs_human | partial | The test `test_artifact_repository_isolates_by_workspace` verifies that artifacts do not leak between separate workspaces, confirming isolation of own… |
| 003 | FR-001 | done | missing | The provided evidence includes only a test description and unrelated service code, but no implementation that neutralizes artifact fields to prevent e… |
| 003 | FR-003 | done | partial | The evidence includes a BREAKOUT_PATTERNS dictionary defining multiple distinct break‑out patterns (e.g., closing tags, fake items, markup in fields, … |
| 003 | FR-006 | done | missing | The provided evidence shows a migration that cleans up existing duplicate records and tests that verify behavior of ingestion, but there is no code or… |
| 003 | FR-011 | done | missing | The provided evidence only references tests for keyword search and unrelated UI changes; none demonstrate that a partially failed run leaves the works… |
| 003 | FR-012 | done | missing | The provided evidence shows UI coverage features, repository and answer service implementations, and a commit mentioning retrieval service, but none d… |
| 003 | FR-016 | done | missing | The provided evidence only describes documentation updates for the spec coverage map and does not show any implementation of retrieval paths being sco… |
| 003 | FR-018 | done | needs_human | The automatic check claimed this is built but cited nothing it was shown; a person should confirm. |
| 003 | FR-020 | done | partial | Tests confirm that on the final attempt both the job and connector are marked failed and the last error message and attempt count are recorded , but t… |
| 003 | FR-025 | needs_human | missing | The provided commit evidence describes implementation of multiple services and mentions using Voyage embeddings, which implies reliance on an external… |
| 003 | FR-026 | needs_human | done | The commit implements citation validation and abstention in answer_svc to match existing test expectations , and the unit test verifies that hallucina… |
| 003 | FR-027 | needs_human | done | The commit 0585097c‑a769‑4250‑8c0e‑f5d249d0948f updates documentation including the README limitations, roadmap, and ADR‑001, satisfying the requireme… |

## Next steps

1. Owner confirms or corrects `eval-labels.md` (T020).
2. Fix the Voyage key, re-embed, and re-run the eval with vector search (`uv run python -m scripts.coverage_eval --workspace-id …`).
3. If `done → missing` persists: raise `MAX_INFERRED` from 5, or retrieve per requirement with the spec title added to the query.
