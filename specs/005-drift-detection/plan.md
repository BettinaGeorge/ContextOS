# Implementation Plan: Drift Detection

**Branch**: `005-drift-detection` | **Date**: 2026-12-10 | **Spec**: `specs/005-drift-detection/spec.md`

## Summary

Store each evidence item's artifact checksum when a coverage run starts (spec 004 already stores requirement text). When a run is read, compare both with the current workspace data and attach a drift record to each requirement. No migration: evidence is JSONB (ADR-010). No new dependency, no model calls.

## Constitution Check

| Principle | How |
|---|---|
| I. Evidence-backed | Drift names the exact cited artifacts that changed |
| II. Deterministic first | Pure checksum and text comparison, no inference |
| V. Narrowest scope | Change since verification only; no git-history mining, no automatic re-judging |
| VI. Isolation | All lookups through workspace-scoped repositories |

## Design

- `backend/src/coverage/drift.py` (stdlib): `requirement_drift(stored_text, current_text, cited, current_checksums)` and `spec_drift(stored_keys, current_requirements)`; pure functions.
- `CoverageService._evidence_item` adds `checksum`.
- `CoverageService.drift(workspace_id, run)`: reload current spec requirements (FR-004/005) and current checksums of cited artifacts (FR-003/006).
- API: each `Requirement` gains `drift: {kind, detail, changed: [{title, source_url, removed}]} | null`; `Run` gains `new_in_spec: [{key, text}]` and `drifted: int`.
- UI: a drift line under the status chip, and a banner when `drifted > 0` or `new_in_spec` is non-empty.

Drift kinds, by precedence: `removed_from_spec` > `spec_changed` > `code_changed` > `code_unknown`.
