# Feature Specification: Spec Coverage Map v1

**Feature Branch**: `004-spec-coverage-map`

**Created**: 2026-12-09

**Status**: Draft (written overnight 2026-12-09 for owner review; implementation built against this draft in stacked PRs, to be adjusted if the review changes it)

**Input**: `docs/prd.md` §11: "For every requirement in a spec, show where it lives in the code, which PR shipped it, what is still missing, with cited evidence or an honest 'not found.'"

## Why this feature exists

Today ContextOS answers one question at a time: "which code implements this doc?" A tech lead who owns a spec has a different question: "how much of this spec is actually built?" Answering it by hand means re-reading the spec and asking the trace question once per requirement. Review tools (Qodo, Rovo, CodeRabbit) only check one PR against one linked spec at merge time. This feature runs the trace workflow over a whole spec and keeps the result.

It reuses what the MVP already does well: deterministic links first (Principle II), hybrid retrieval (ADR-006), escaped evidence (ADR-008), validated citations and abstention (Principle I), and step-wise work that fits Vercel's function limit (ADR-009).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See every requirement's status with evidence (Priority: P1)

A tech lead opens the Coverage page, picks a spec file from the connected repo (for example `specs/003-reliability-hardening/spec.md`) and runs coverage. Each requirement appears with a status of done, partial, missing or needs a human, a one-sentence reason, and links to the code, commits or PRs that support it. Each link says whether it is an explicit link or an inferred match.

**Why this priority**: This is the product (PRD §11). Everything else builds on it.

**Independent Test**: Seed a workspace with a spec, a tasks file, source files and commits. Run coverage with a fake model. Check each requirement's status, evidence and labels.

**Acceptance Scenarios**:

1. **Given** a spec with requirement lines `**FR-001**` … `**FR-005**`, **When** coverage runs, **Then** exactly five requirements are listed, in spec order, each with its key, text and line number.
2. **Given** a commit whose message names the spec number and a task that references FR-002, **When** coverage runs, **Then** that commit is shown as explicit evidence for FR-002.
3. **Given** the model says "done" but cites only ids that were not in the evidence it was given, **When** the result is validated, **Then** the requirement is stored as needs a human, not done.
4. **Given** the model says "missing", **When** the result is stored, **Then** no citation is required and the reason says no implementing evidence was found.
5. **Given** a requirement whose only retrieved evidence is the spec's own folder (spec, plan, tasks), **When** coverage runs, **Then** those files are not used as evidence, because a spec cannot prove itself built. The same holds for other intent documents such as the PRD and ADRs.

---

### User Story 2 - Large specs finish within hosting limits and survive rate limits (Priority: P1)

A spec with 27 requirements is processed in steps. Each step runs for a bounded time, and the page shows progress ("12 of 27 checked") until the run completes. If the model provider rate-limits a request, that requirement stays pending and is retried on the next step; the run does not fail.

**Why this priority**: Without it, the feature cannot run on the live Vercel Hobby deployment (300s cap) or on Groq's free tier.

**Independent Test**: Run with a fake model that sleeps or raises a rate-limit error, and a small time budget, and check that progress is partial after one step and complete after enough steps.

**Acceptance Scenarios**:

1. **Given** a run with more requirements than fit in one step's time budget, **When** one work step is called, **Then** some requirements are judged, the rest stay pending, and the run reports how many are done.
2. **Given** the model raises a rate-limit error on a requirement, **When** the step ends, **Then** that requirement is still pending and the run is still running.
3. **Given** a completed run, **When** the page is reopened, **Then** the stored result is shown without calling the model again.

---

### User Story 3 - Notion specs (Priority: P3)

The same flow works when the spec is a connected Notion page whose text uses requirement IDs, or MUST/SHALL bullet lines.

**Independent Test**: A Notion document artifact with requirement lines is listed as a spec and parsed.

**Acceptance Scenarios**:

1. **Given** a Notion document whose content contains "FR-001: …" lines, **When** specs are listed, **Then** it appears and its requirements parse.
2. **Given** a spec with no requirement IDs but bullet lines containing MUST or SHALL, **When** it is parsed, **Then** each such line becomes a requirement keyed R-1, R-2, … in order.

### Edge Cases

- A spec with no parseable requirements: the run is not created and the API returns a clear error.
- The same requirement ID appears twice in one spec: the first occurrence wins; later duplicates are ignored.
- An FR ID mentioned in code without a spec number (for example a comment "FR-013" in `answer_svc.py`): ambiguous across specs, so it is never an explicit link. Retrieval may still surface it as inferred.
- A tasks file marks a task done (`[x]`): this is shown as a claim beside the requirement, never used as the status by itself.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST list, for the user's workspace, the specs available for coverage: ingested repository files named `spec.md`, and Notion documents whose content contains at least one parseable requirement.
- **FR-002**: System MUST parse requirements from spec text: lines containing a bold `**FR-NNN**` or `**REQ-NNN**` key (or the same key followed by a colon at line start in plain text), and, only when no keyed lines exist, bullet lines containing MUST, MUST NOT or SHALL, keyed `R-1`, `R-2`, … Each requirement records its key, text and line number.
- **FR-003**: System MUST rebuild a repository spec's full text from its stored chunks, in line order, before parsing it.
- **FR-004**: System MUST find explicit evidence for each requirement, in this order: (a) tasks in the spec's own `tasks.md` that mention the requirement key; (b) ingested source files whose path appears in such a task; (c) commits and pull requests whose text names the spec number and either the requirement key or one of those task IDs (ranges like `T031-T032` expand); (d) source files whose text names both the spec number and the requirement key.
- **FR-005**: System MUST add inferred evidence from the existing keyword + vector retrieval using the requirement text, labeled inferred, and MUST exclude intent documents from evidence: any file under `specs/`, `.specify/` or `docs/`, any Markdown or plain-text file, and Notion pages (specs, plans, ADRs, READMEs and the PRD describe what should exist, not what does).
- **FR-006**: System MUST assign each requirement exactly one status: `done`, `partial`, `missing` or `needs_human`.
- **FR-007**: System MUST store `done` or `partial` only when at least one citation the model gave is an artifact from the evidence it was shown; otherwise the status becomes `needs_human`.
- **FR-008**: System MUST allow `missing` without citations, and MUST store `needs_human` when the model's reply cannot be parsed.
- **FR-009**: System MUST treat requirement text, spec text and evidence as untrusted content, escaped inside delimited blocks, never as instructions (Principle III, ADR-008).
- **FR-010**: System MUST process a run in steps, each bounded by a time budget below the hosting limit, and report progress (judged count and total) after each step.
- **FR-011**: System MUST leave a requirement pending, not failed, when the model call is rate-limited or hits a transient provider error (connection, 5xx), so a later step retries it. A rejected request for one requirement (HTTP 400) stores `needs_human`, so one bad requirement cannot stall a run forever. A configuration error that would fail every requirement (rejected key, retired model) stops the step with a clear error and leaves requirements pending.
- **FR-012**: System MUST persist each run and its per-requirement results, and MUST return the latest run for a spec without recomputing it.
- **FR-013**: System MUST scope runs, results and every query by workspace (Principle VI).
- **FR-014**: System MUST show, beside each requirement, the tasks that reference it and whether each is checked, labeled as the spec author's claim.
- **FR-015**: System MUST NOT add a new external service or dependency.
- **FR-016**: The feature MUST ship with a labeled eval set (requirements of specs 001–003 with hand-assigned statuses) and a script that reports agreement between a run and the labels.

### Key Entities

- **Coverage run**: one execution of coverage over one spec in one workspace. Holds the spec reference, status (running, complete), counts and timestamps.
- **Requirement result**: one requirement in a run. Holds key, text, line, position, status (pending until judged), reason, evidence list (artifact id, title, URL, type, origin, why it was linked), task claims, and when it was judged.

## Success Criteria *(mandatory)*

- **SC-001**: On this repository's specs 001–003, at least 80% of requirements receive the same status as the hand labels (PRD §11).
- **SC-002**: Zero stored `done` or `partial` results lack a citation to an artifact that was in that requirement's evidence.
- **SC-003**: A coverage run over a 27-requirement spec completes on the live deployment using only step calls of at most 200 seconds each.
- **SC-004**: A tech lead can read a completed spec's coverage in under a minute, with no database work.

## Assumptions

- The connected repository follows the Spec Kit layout (`specs/NNN-name/spec.md`, `tasks.md`) for the best results; other layouts still get inferred evidence.
- Groq's free tier is enough for specs of up to ~30 requirements when processed in steps.
- Commit history beyond the 100 most recent commits is not ingested (feature 001), so older explicit links may be missed.
