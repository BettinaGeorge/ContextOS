# ADR-009: Host frontend and backend on Vercel; drive ingestion step-wise

Status: Accepted. Supersedes ADR-001's "Backend hosting: Render free web service tier".

## Context

ADR-001 put the backend on Render's free tier. In practice the Render account started incurring charges, which breaks the $0 constraint (constitution: $0 for anything requiring a payment method). One platform for both halves is also simpler to operate and gives the demo a single URL.

Vercel Hobby is free with no card, and Vercel Services deploy the Next.js frontend and the FastAPI backend as one project. The catch: Vercel functions only run while serving a request (Hobby max: 300s), so the backend's in-process job poller (`core/job_worker.py`) can't run there, and a full ingestion — paced to Voyage's free-tier 3 RPM — can take longer than 300s. Vercel Daemons could host a poller, but Hobby's daemon quota (420 GB-hours/month) runs out after ~17 days of a 1 GiB instance running non-stop, and Daemons are in beta.

## Decision

- **Hosting:** one Vercel project with two services (`vercel.json`): `frontend` at `/`, `backend` at `/api/*`. Vercel forwards the original `/api/...` path, so a small middleware in `src/main.py` strips the prefix and FastAPI's routes stay unchanged (a `request.path` transform in `vercel.json` was tried first and did not apply on the live deployment). The browser calls the backend same-origin (`NEXT_PUBLIC_API_BASE_URL=/api`), so no CORS and no service bindings are needed: there are no server-to-server calls.
- **Ingestion:** a new `POST /ingest/work` advances the workspace's active job by one time-boxed step (≤200s): first a *fetch* step that stores artifacts without embeddings and sets `jobs.fetched_at` in the same commit, then *embed* steps that embed stored artifacts in paced batches until none remain, then relationship extraction and completion. The Ingestion page calls it in a loop, one call in flight, while any connector is ingesting.
- **Local dev:** unchanged. The in-process worker still runs everywhere except Vercel (`VERCEL=1` is set automatically there).

| Aspect | Choice | Why |
|---|---|---|
| Backend host | Vercel Services (Hobby) | $0, no card; one project, one domain |
| Background work | Request-driven steps | Fits the 300s function cap; no always-on compute to pay for or exhaust |
| Database | Supabase (unchanged), via its **Session pooler** URL | Supabase's direct connection is IPv6-only; Vercel needs the IPv4 pooler |

## Consequences

- Ingestion only progresses while the Ingestion page is open. Acceptable for a single-user demo; revisit if ingestion must run unattended.
- A fetch step that times out never commits, so its job is retried (up to 3 attempts) once it's been running for 6 minutes without `fetched_at`.
- Adds one nullable column (`jobs.fetched_at`, migration `7c1e2a9b4d10`).
- Real deployment moves from a non-goal to in scope (CLAUDE.md, roadmap updated).

## Interaction with ADR-005 and ADR-007 (added when merged on top of spec 003)

- The fetch step stages rows through the same idempotent path as the worker (ADR-005): pieces are matched by identity and checksum, upserted in place, and new or changed pieces are stored without an embedding. Unchanged pieces keep theirs, so a re-sync with no changes makes no Voyage calls.
- A failed step follows ADR-007's retry policy: permanent errors fail at once; otherwise the job is requeued with backoff, and `/ingest/work` reports it as waiting until `next_attempt_at`. The fetch-timeout recovery uses the same attempt limit.
- ADR-007's 60-minute abandoned-job sweep runs only when a new sync is triggered. A step-wise job whose embedding phase runs longer than that and is re-triggered would be swept; that is harmless because staging is idempotent.

## Migration ordering note (2026-12-09)

Supabase was first migrated with `7c1e2a9b4d10` directly after `4500f22c8686`. Merging spec 003 inserted `a7d3c91e5b20` between them, so `alembic upgrade head` would have treated the database as current and skipped it. The database was still empty, so it was rebuilt from the full chain. Before reordering or inserting migrations, check every database that already ran the old order.
