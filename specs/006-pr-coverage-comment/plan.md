# Implementation Plan: Coverage Delta Comment on Pull Requests

**Branch**: `006-pr-coverage-comment` | **Date**: 2026-12-10 | **Spec**: `specs/006-pr-coverage-comment/spec.md`

## Design

- `backend/scripts/coverage_delta.py`: standard library only. Reads each revision through `git ls-tree`, `git show`, `git grep` and `git log` (argument lists, never a shell string, FR-008). Builds `Record`s and calls `src.coverage.requirements` and `src.coverage.links` (stdlib-only by design since spec 004).
- `traced_at(rev) -> {spec_folder: Traced(title, keys, total, lines)}`; `delta(base, head) -> list[SpecDelta]`; `render(deltas, repo, head_sha) -> markdown`; `post(markdown)` upserts the comment marked `<!-- contextos-coverage -->` through the REST API with `urllib`.
- `.github/workflows/coverage-comment.yml`: `pull_request` (opened, synchronize, reopened), `permissions: {contents: read, pull-requests: write}`, `fetch-depth: 0`, runs `python3 backend/scripts/coverage_delta.py --base <base sha> --head <head sha> --post`.

## Constitution Check

| Principle | How |
|---|---|
| I. Evidence | Only explicit links count; the comment says traced ≠ verified (FR-004) |
| II. Deterministic | No model, no inference |
| III. Untrusted content | Commit and file text are only regex-matched; git is called with argument lists |
| V. Narrowest scope | No app account, no hosted API, no GitHub App (an App would need owner registration) |
| Budget | $0: runs on the repo's own Actions minutes |
