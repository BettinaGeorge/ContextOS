# Feature Specification: Coverage Delta Comment on Pull Requests

**Feature Branch**: `006-pr-coverage-comment`

**Created**: 2026-12-10

**Status**: Draft (written overnight 2026-12-10 for owner review; built against this draft)

**Input**: `docs/prd.md` §11: "A GitHub Action that comments 'this PR moves spec 003 from 7/12 to 9/12 requirements,' with links."

## Why this feature exists

The coverage map lives in the web app; reviewers live in pull requests. A comment that says which spec requirements a PR traces puts the map where review already happens, and it is the free distribution path the PRD's business model relies on ("a free GitHub Action that posts a coverage summary on each PR").

## The deliberate limit

The Action runs inside the repository's own CI with no ContextOS account, no secrets and no model calls. It can therefore only report **traced** requirements: those with an explicit, deterministic link (spec 004 FR-004 rules) to something that exists in the repository. It never says "done": judging needs the model and lives in the app. The comment says so.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See a PR's effect on spec coverage (Priority: P1)

A developer opens a PR whose commits say "(003 T031)" and add a file that task T031 lists. A comment appears: "spec 003 · Reliability hardening: 18 → 20 of 27 requirements traced (+FR-012, +FR-013)", with each requirement linked to its line in the spec. Pushing more commits updates the same comment instead of adding new ones.

**Acceptance Scenarios**:

1. **Given** a PR that adds a file listed by a task that references FR-012, **When** the Action runs, **Then** the comment shows FR-012 as newly traced for that spec.
2. **Given** a PR whose commit message names the spec number and a task referencing FR-013, **When** the Action runs, **Then** FR-013 counts as traced at the PR head.
3. **Given** a PR that adds a new spec folder, **When** the Action runs, **Then** the comment shows that spec as new with its traced count.
4. **Given** a PR that changes no spec's traced set, **When** the Action runs and no comment exists yet, **Then** no comment is created (no noise).
5. **Given** a previous comment exists, **When** the Action runs again, **Then** it updates that comment in place.
6. **Given** a PR from a fork, where the token cannot write comments, **When** the Action runs, **Then** the summary is written to the job summary and the job still passes.

## Requirements *(mandatory)*

- **FR-001**: The Action MUST compute, for every `specs/*/spec.md` at the PR base and at the PR head, the set of requirements with at least one explicit link, reusing the spec 004 parsing and link rules unchanged.
- **FR-002**: Explicit links MUST be computed from the repository at each revision: tasks in the spec's `tasks.md` naming the key whose listed files exist and are not intent documents; commit messages reachable from that revision naming the spec number and the key or a linked task; and source files naming both the spec number and the key.
- **FR-003**: The comment MUST show, per spec whose traced set changed, the before and after counts out of the total, and the keys gained and lost, each linked to the requirement's line in the spec at the PR head.
- **FR-004**: The comment MUST state that "traced" means an explicit link exists, not that the requirement is verified as built.
- **FR-005**: The Action MUST update one marked comment per PR rather than add a new one per run, and MUST NOT create a comment when nothing changed.
- **FR-006**: The Action MUST NOT need secrets beyond the default `GITHUB_TOKEN`, MUST NOT call a model, and MUST NOT install dependencies (standard library only).
- **FR-007**: The Action MUST always write the summary to the job summary, and MUST NOT fail the job when posting the comment is not permitted.
- **FR-008**: Ingested repository text (commit messages, file contents) MUST only be matched against patterns, never executed or interpolated into shell commands.

## Success Criteria *(mandatory)*

- **SC-001**: On this repository, the Action posts a correct comment on its own PR within two minutes, using no secrets.
- **SC-002**: Re-running the Action on the same PR leaves exactly one ContextOS comment.
