# ContextOS handoff (for Claude Code)

Read this first, then `CLAUDE.md`, `docs/prd.md` and `.specify/memory/constitution.md`. Last updated 2026-12-09.

## Who you're working with

Bettina George, the owner and only developer. This project is part of her learning and her job search, so:

- **Teach as you build.** Explain the concept behind each change in plain words, so she can defend every decision in an interview.
- **Do the work, don't hand it back.** Run commands, commit and push yourself. Hand her only what needs her: passwords, API keys, OAuth consent, approvals.
- **Keep replies short** and end them with a short list of open items.
- **Keep PRs small:** one feature per PR, aiming for under ~400 lines. PR #5 was 80 files and is the counter-example.
- **Write review replies in her voice**, as drafts she posts herself. Don't post comments as her.

## Current state

- **Live:** https://contextos-omega.vercel.app (frontend + backend on one Vercel Hobby project, `contextos`, team `bettinageorges-projects`). Every merge to `main` deploys to production.
- **Database:** Supabase project `ContextOS` (ref `jcxmoiwuzzsfulwxlicm`, free plan, us-east-2). Schema is at Alembic head `7c1e2a9b4d10`, with RLS enabled on all tables. The backend connects as the `postgres` role through the Session pooler, so RLS doesn't block it. It just keeps the public anon key from reading data.
- **Merged:** specs 001–003 + the redesign + Vercel deploy (PR #5).
- **Open:** PR #6, which addresses the PR #5 review (narrower permanent-failure check, workspace-scoped job queries).
- **Not yet verified live:** sign-in by magic link, GitHub/Notion connect and a full sync on production.

## Architecture in one breath

Next.js App Router frontend (`frontend/`) and FastAPI backend (`backend/`) are served from one domain. `vercel.json` routes `/api/*` to the backend service, and a middleware in `backend/src/main.py` strips the `/api` prefix. There is no background worker on Vercel. The status page calls `POST /api/ingest/work` in a loop, and each call does one time-boxed step: fetch, then embed batches, then relationship extraction (ADR-009). Ingestion is idempotent by identity + checksum (ADR-005). Retries and job claiming follow ADR-007. Retrieved content is escaped before it reaches the LLM (ADR-008). Search is pgvector + Postgres full-text with rank fusion (ADR-006).

## Environment variables (names only; values live in Vercel and her local `.env`)

`DATABASE_URL` (Session pooler, `postgresql+asyncpg://`), `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`, `GROQ_API_KEY`, `VOYAGE_API_KEY`, `TOKEN_ENCRYPTION_KEY`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_API_BASE_URL=/api`. Never print, log or commit values.

## Gotchas already learned the hard way

- **Migration order:** before inserting or reordering an Alembic migration, check every database that already ran the old order. Supabase had to be rebuilt once because of this (ADR-009 note).
- **Free-tier limits:** Voyage allows 3 requests a minute (the code paces 21s between requests). Vercel Hobby functions are cut off at 300s, so `/ingest/work` steps stay under ~200s. Supabase pauses free projects after 7 days idle; resume from the dashboard.
- **The in-process job worker** runs only locally. It's skipped when the `VERCEL` env var is set.
- **Tests:** `uv run pytest` needs a local Postgres + pgvector (see `CLAUDE.md`). Currently 164 pass and 8 are skipped. Frontend: `pnpm test` (6 pass).
- **`CLAUDE.md` is partly stale:** it still says `backend/` and `frontend/` don't exist yet. Fix it in a small docs PR.

## What's next (product direction)

Strategy doc: https://claude.ai/artifact/GebiTPP6oorM2YqDsrSBdE. In short: the wedge is a **living spec coverage map**. For every requirement in a spec, show the code and PRs that implement it (done / partial / missing / needs a human), plus drift over time, each with cited evidence or an honest "not found."

Suggested order, each through the Spec Kit flow (`/speckit-specify` → `/speckit-plan` → `/speckit-tasks` → `/speckit-implement`):

1. **Pitch-ready MVP:** verify sign-in and a full sync live; seed a demo workspace (this repo + one Notion spec page). No new spec needed.
2. **Spec 004 – spec coverage map v1:** start with repo markdown specs (`specs/*/spec.md`), then Notion.
3. **Spec 005 – drift detection.**
4. **Spec 006 – PR comment with coverage delta** (GitHub App).
5. **Jira connector** (planned in `docs/roadmap.md`).
