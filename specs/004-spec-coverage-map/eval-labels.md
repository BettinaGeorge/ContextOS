# Coverage eval labels (specs 001–003)

**Status:** DRAFT labels written by Claude on 2026-12-10 for the owner to confirm or correct (task T020). Labels set by the system's builder alone are weak ground truth.

**Labeling rule:** the status an ideal reviewer with full access to `main` would give. Requirements that can only be shown by *absence* (MUST NOT), by process, or by documentation are labeled `needs_human`, because the coverage map deliberately does not accept intent documents as evidence (FR-005).

**Order of work, for honesty:** spec 002 and 003 labels were committed *before* coverage was run on those specs. Spec 001 labels were written *after* seeing a run on spec 001, so treat them with extra suspicion.

| spec | key | label | note |
|---|---|---|---|
| 001 | FR-001 | done |  |
| 001 | FR-002 | done |  |
| 001 | FR-003 | done |  |
| 001 | FR-004 | done | Contributors enrich author fields instead of being their own artifact; a documented choice, so done. |
| 001 | FR-005 | done |  |
| 001 | FR-006 | done |  |
| 001 | FR-007 | done |  |
| 001 | FR-008 | done |  |
| 001 | FR-009 | done |  |
| 001 | FR-010 | done |  |
| 001 | FR-011 | done |  |
| 001 | FR-012 | done |  |
| 001 | FR-013 | done |  |
| 001 | FR-014 | done |  |
| 001 | FR-015 | done |  |
| 001 | FR-016 | done |  |
| 001 | FR-017 | done |  |
| 002 | FR-001 | missing | No Google/GitHub OAuth sign-in on main; only on the old 002-wip branch. |
| 002 | FR-002 | missing | Main still connects GitHub with a typed owner/repo and token. |
| 002 | FR-003 | missing | Main still connects Notion with a pasted token and page IDs. |
| 002 | FR-004 | done | Token encryption at rest from spec 001 still applies. |
| 002 | FR-005 | missing | No multi-project dashboard on main. |
| 002 | FR-006 | missing | No add-project flow on main. |
| 002 | FR-007 | missing | WorkspaceRepository.get_by_owner returns one workspace. |
| 002 | FR-008 | missing | No OAuth consent flow to cancel. |
| 002 | FR-009 | needs_human | A MUST NOT: absence can't be shown with code evidence. |
| 003 | FR-001 | done |  |
| 003 | FR-002 | done |  |
| 003 | FR-003 | done |  |
| 003 | FR-004 | done |  |
| 003 | FR-005 | done |  |
| 003 | FR-006 | done |  |
| 003 | FR-007 | done |  |
| 003 | FR-008 | done |  |
| 003 | FR-009 | done |  |
| 003 | FR-010 | done |  |
| 003 | FR-011 | done |  |
| 003 | FR-012 | done |  |
| 003 | FR-013 | done |  |
| 003 | FR-014 | done |  |
| 003 | FR-015 | done |  |
| 003 | FR-016 | done |  |
| 003 | FR-017 | done |  |
| 003 | FR-018 | done |  |
| 003 | FR-019 | done |  |
| 003 | FR-020 | done |  |
| 003 | FR-021 | done |  |
| 003 | FR-022 | done |  |
| 003 | FR-023 | done |  |
| 003 | FR-024 | done |  |
| 003 | FR-025 | needs_human | A MUST NOT about dependencies: absence can't be shown with code evidence. |
| 003 | FR-026 | needs_human | A process rule about not editing test assertions: not visible in code. |
| 003 | FR-027 | needs_human | About documentation updates; docs are intent documents and excluded from evidence by design. |
