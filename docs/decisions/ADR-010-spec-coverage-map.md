# ADR-010: Spec coverage map — storage, linking order and step-wise judging

Status: Proposed (2026-12-09, with `specs/004-spec-coverage-map/`).

## Context

PRD §11 makes a living spec coverage map the product direction. Each requirement in a spec needs a status (done / partial / missing / needs a human) backed by cited evidence. Three constraints shape the design: Vercel Hobby's 300s function cap (ADR-009), Groq's and Voyage's free-tier rate limits, and the constitution's rules on evidence (I), deterministic links (II) and untrusted content (III).

## Decision

- **Storage:** two new tables, `coverage_runs` and `requirement_coverage`. Evidence is stored as a JSONB list on each requirement result, not as rows in `relationships`. A requirement is not an artifact, and a run is a point-in-time judgment; keeping it separate leaves the artifact graph untouched and makes a run easy to discard or repeat.
- **Linking order:** explicit evidence first, from Spec Kit conventions already used in this repo: tasks that name the requirement key, the file paths in those tasks, and commits or PRs that name the spec number plus the key or a linked task ID. Then inferred evidence from the existing hybrid retrieval (ADR-006). Each item keeps its origin label and a short "why linked" note. A bare `FR-013` without a spec number is never explicit, because every spec has an FR-013.
- **A spec cannot prove itself:** files under the spec's own `specs/NNN-*/` folder are excluded from evidence.
- **Judging:** one Groq call per requirement with a dedicated system prompt. The reply's first line is a status, then `[cite:ID]` markers. Citations are validated against the evidence actually sent, as in `AnswerService`; a done or partial status without a valid citation is stored as needs a human.
- **Step-wise work:** `POST /coverage/runs/{id}/work` judges pending requirements until a time budget (default 150s) is spent, mirroring `/ingest/work`. A rate-limit or provider error leaves the requirement pending for the next step.
- **Embeddings:** retrieval for a whole run embeds all requirement texts in one Voyage batch call when the run starts, instead of one call per requirement, to stay within 3 requests a minute. If embedding fails, the run continues with keyword search only, and the step reports that vector search was skipped.

| Aspect | Choice | Why |
|---|---|---|
| Evidence storage | JSONB on the result row | A judgment, not part of the artifact graph |
| Explicit links | Spec Kit tasks, paths, spec number + key | Deterministic, already in use here |
| Model calls | One per requirement, step-wise | Small prompts, fits rate limits and the 300s cap |
| Cost | $0, no new dependency | Constitution budget rule |

## Consequences

- One new migration with two tables (RLS enabled to match the rest of the schema).
- Coverage of a large spec only progresses while the Coverage page is open, like ingestion (ADR-009).
- Labels from tasks.md checkboxes are shown as the author's claim, never as the status.
- Repositories that don't follow the Spec Kit layout get inferred evidence only, until other conventions are added.
