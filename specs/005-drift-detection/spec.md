# Feature Specification: Drift Detection

**Feature Branch**: `005-drift-detection`

**Created**: 2026-12-10

**Status**: Draft (written overnight 2026-12-10 for owner review; built against this draft)

**Input**: `docs/prd.md` §11: "Flag requirements whose implementing code changed after the spec, and spec lines edited after the code shipped."

## Why this feature exists

A coverage run (spec 004) is a judgment at one point in time. The day after, someone edits the retry code or rewrites FR-007, and the map still says "done." A tech lead needs to know which results can no longer be trusted, without paying for a full re-run to find out.

## What "drift" means here

Drift is **change since a requirement was verified**, measured against what the coverage run stored. It is not a git-history analysis. This keeps it deterministic, free (no model calls) and possible on the hosting we have: ingestion already updates each stored artifact in place and records a content checksum (ADR-005).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See which results went stale (Priority: P1)

A tech lead opens a completed coverage run. Requirements whose cited code changed since they were judged show "Code changed since verified." Requirements whose text in the spec changed show "Spec changed since verified." Requirements added to the spec after the run show as "New, not checked yet," and removed ones as "Removed from spec." A banner counts the drifted requirements and suggests re-running coverage.

**Independent Test**: Run coverage, change a cited artifact's stored content and checksum, edit one requirement's text in the stored spec, add a new requirement, and read the run again.

**Acceptance Scenarios**:

1. **Given** a done requirement whose cited artifact's checksum changed after the run, **When** the run is read, **Then** that requirement is marked `code_changed`, naming the changed artifact.
2. **Given** a cited artifact that no longer exists, **When** the run is read, **Then** the requirement is marked `code_changed` with the artifact reported as removed.
3. **Given** a requirement whose text in the current spec differs from the text stored in the run, **When** the run is read, **Then** it is marked `spec_changed`.
4. **Given** a requirement key present in the current spec but not in the run, **When** the run is read, **Then** it is listed as `new_in_spec`.
5. **Given** a requirement key in the run that the current spec no longer has, **When** the run is read, **Then** it is marked `removed_from_spec`.
6. **Given** nothing changed, **When** the run is read, **Then** no drift is reported.
7. **Given** a missing or needs-human requirement, **When** only uncited evidence changed, **Then** no code drift is reported for it (there was no verified claim to go stale).

### Edge Cases

- Source files are stored as line-range chunks; an edit that shifts chunk boundaries changes a cited chunk's checksum even if the relevant lines did not change. This is reported as drift, worded as "the cited code changed," which is true.
- Runs made before this feature have no stored checksums: their code drift is "unknown," never a false "no drift."
- The spec file itself was deleted: every requirement is `removed_from_spec`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST record, for each evidence item of a coverage run, the cited artifact's content checksum at the time the run started.
- **FR-002**: System MUST compute drift when a run is read, without model calls, by comparing stored checksums and requirement texts with the current workspace data.
- **FR-003**: System MUST mark a requirement `code_changed` when any evidence item the judge cited for it has a different checksum now, or no longer exists, and MUST name those artifacts.
- **FR-004**: System MUST mark a requirement `spec_changed` when its text in the current spec differs from the text stored in the run (ignoring whitespace differences).
- **FR-005**: System MUST mark a requirement `removed_from_spec` when the current spec no longer contains its key, and MUST list keys present in the current spec but absent from the run as `new_in_spec`.
- **FR-006**: System MUST report code drift as unknown, not absent, for evidence recorded without a checksum.
- **FR-007**: The Coverage page MUST show each requirement's drift beside its status, and a summary count with a suggestion to re-run coverage.
- **FR-008**: Drift checks MUST stay scoped to the requesting workspace (Principle VI).

## Success Criteria *(mandatory)*

- **SC-001**: After editing one cited file and one requirement line and re-syncing, reading the run flags exactly those two requirements.
- **SC-002**: Reading a run with drift makes zero model calls.

## Assumptions

- The workspace has been re-synced after the change (drift is measured against ingested data, not live GitHub).
