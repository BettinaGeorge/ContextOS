"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useSession } from "@/lib/useSession";
import {
  ApiError,
  getCoverageRun,
  listCoverageSpecs,
  startCoverageRun,
  workCoverageRun,
  type CoverageRequirement,
  type CoverageRun,
  type CoverageSpec,
  type CoverageStatus,
} from "@/lib/api";
import { AppShell, Loading } from "@/components/ctx/shell";

// A step that judged nothing means the model provider is rate-limiting us (FR-011).
const RATE_LIMIT_WAIT_MS = 20_000;

const STATUS: Record<CoverageStatus, { label: string; color: string; icon: string }> = {
  done: { label: "Done", color: "var(--ctx-ok)", icon: "✓" },
  partial: { label: "Partial", color: "var(--ctx-amber)", icon: "◐" },
  missing: { label: "Missing", color: "var(--ctx-coral)", icon: "✕" },
  needs_human: { label: "Needs a human", color: "var(--ctx-violet)", icon: "?" },
  pending: { label: "Checking…", color: "var(--ctx-muted)", icon: "…" },
};

// Same visual language as the Ask page: solid = explicit link, dashed = inferred match.
const ORIGIN: Record<string, { label: string; style: React.CSSProperties }> = {
  explicit: { label: "Explicit link", style: { color: "var(--ctx-indigo-text)", border: "1px solid currentColor" } },
  inferred: { label: "Inferred match", style: { color: "var(--ctx-amber)", border: "1px dashed currentColor" } },
};

function StatusChip({ status }: { status: CoverageStatus }) {
  const s = STATUS[status];
  return (
    <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold" style={{ color: s.color, border: "1px solid currentColor" }}>
      <span aria-hidden="true">{s.icon}</span>
      {s.label}
    </span>
  );
}

const DRIFT_LABEL: Record<string, string> = {
  code_changed: "Code changed since verified",
  spec_changed: "Spec changed since verified",
  removed_from_spec: "Removed from spec",
  code_unknown: "Drift not tracked for this run",
};

function DriftLine({ drift }: { drift: NonNullable<CoverageRequirement["drift"]> }) {
  const color = drift.kind === "code_unknown" ? "var(--ctx-muted)" : "var(--ctx-amber)";
  return (
    <div className="flex flex-col gap-1 rounded-[12px] px-3 py-2 text-[13px]" style={{ color, border: `1px dashed ${color}` }}>
      <span className="font-semibold">⚠ {DRIFT_LABEL[drift.kind] ?? drift.kind}</span>
      <span>{drift.detail}</span>
      {drift.changed.map((c) => (
        <a key={c.artifact_id} href={c.source_url} target="_blank" rel="noopener noreferrer" className="ctx-mono break-all hover:underline">
          {c.title}{c.removed ? " (removed)" : ""}
        </a>
      ))}
    </div>
  );
}

function RequirementRow({ req }: { req: CoverageRequirement }) {
  return (
    <li data-testid={`req-${req.key}`} className="ctx-field flex flex-col gap-2.5 rounded-[18px] p-4">
      <div className="flex flex-wrap items-start gap-3">
        <span className="ctx-mono text-[13px] font-semibold">{req.key}</span>
        <span className="ctx-muted text-xs">line {req.line}</span>
        <span className="ml-auto"><StatusChip status={req.status} /></span>
      </div>
      <p className="text-[15px] leading-snug">{req.text}</p>
      {req.drift && <DriftLine drift={req.drift} />}
      {req.reason && <p className="ctx-muted text-sm leading-relaxed">{req.reason}</p>}
      {req.evidence.length > 0 && (
        <ul className="flex flex-col gap-1.5">
          {req.evidence.map((e) => (
            <li key={e.artifact_id} className="flex flex-wrap items-center gap-2 text-[13px]">
              <span className="rounded-full px-2 py-0.5 text-[11px] font-semibold" style={ORIGIN[e.origin]?.style}>
                {ORIGIN[e.origin]?.label ?? e.origin}
              </span>
              {e.cited && <span className="text-[11px] font-semibold" style={{ color: "var(--ctx-ok)" }}>cited</span>}
              <a href={e.source_url} target="_blank" rel="noopener noreferrer" className="ctx-mono break-all underline-offset-2 hover:underline">
                {e.title}
              </a>
              <span className="ctx-muted">· {e.why}</span>
            </li>
          ))}
        </ul>
      )}
      {req.task_claims.length > 0 && (
        <p className="ctx-muted text-xs">
          tasks.md claims (author&apos;s word, not proof):{" "}
          {req.task_claims.map((t) => `${t.task_id} ${t.done ? "☑" : "☐"}`).join(", ")}
        </p>
      )}
    </li>
  );
}

export default function CoveragePage() {
  const { token, loading } = useSession();
  const [specs, setSpecs] = useState<CoverageSpec[] | null>(null);
  const [run, setRun] = useState<CoverageRun | null>(null);
  const [busy, setBusy] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cancelled = useRef(false);

  useEffect(() => {
    cancelled.current = false;
    return () => {
      cancelled.current = true;
    };
  }, []);

  useEffect(() => {
    if (!token) return;
    listCoverageSpecs(token)
      .then(setSpecs)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load specs"));
  }, [token]);

  const drive = useCallback(
    async (current: CoverageRun) => {
      if (!token) return;
      let latest = current;
      while (latest.status === "running" && !cancelled.current) {
        const before = latest.judged;
        latest = await workCoverageRun(token, latest.run_id);
        if (cancelled.current) return;
        setRun(latest);
        if (latest.status === "running" && latest.judged === before) {
          setWaiting(true);
          await new Promise((resolve) => setTimeout(resolve, RATE_LIMIT_WAIT_MS));
          setWaiting(false);
        }
      }
    },
    [token],
  );

  async function act(fn: () => Promise<CoverageRun>) {
    setBusy(true);
    setError(null);
    try {
      const loaded = await fn();
      setRun(loaded);
      await drive(loaded);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Coverage failed");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <Loading />;

  const progress = run && run.total ? Math.round((run.judged / run.total) * 100) : 0;

  return (
    <AppShell
      title="Spec coverage"
      subtitle="How much of each spec is actually built, with the evidence for every requirement."
    >
      <section className="ctx-glass flex flex-col gap-3 rounded-[28px] p-6">
        <p className="ctx-label">Specs</p>
        {specs === null && !error && <p className="ctx-muted text-sm">Loading specs…</p>}
        {specs?.length === 0 && (
          <p className="ctx-muted text-sm">No specs found. Sync a repository with specs/*/spec.md files, or a Notion page with FR-001 style requirements.</p>
        )}
        <ul className="flex flex-col gap-2">
          {specs?.map((s) => (
            <li key={s.spec_ref} className="ctx-field flex flex-wrap items-center gap-3 rounded-[18px] px-4 py-3">
              <div className="flex min-w-0 flex-[1_1_260px] flex-col">
                <span className="font-medium">{s.title}</span>
                <span className="ctx-mono ctx-muted truncate text-xs">{s.kind === "notion" ? "Notion page" : s.spec_ref}</span>
              </div>
              {s.latest_run && (
                <button type="button" disabled={busy} onClick={() => act(() => getCoverageRun(token!, s.latest_run!.run_id))} className="cursor-pointer rounded-full px-4 py-2 text-sm font-semibold disabled:opacity-60" style={{ border: "1px solid var(--ctx-line)" }}>
                  Open last run
                </button>
              )}
              <button type="button" disabled={busy} onClick={() => act(() => startCoverageRun(token!, s.spec_ref))} aria-label={`Run coverage for ${s.title}`} className="ctx-cta cursor-pointer rounded-full px-5 py-2 text-sm font-semibold disabled:opacity-60">
                Run coverage
              </button>
            </li>
          ))}
        </ul>
        {error && <p className="text-sm" style={{ color: "var(--ctx-coral)" }}>{error}</p>}
      </section>

      {run && (
        <section data-testid="coverage-run" className="ctx-glass flex flex-col gap-4 rounded-[28px] p-6">
          <div className="flex flex-wrap items-baseline gap-3">
            <h2 className="ctx-serif m-0 text-[28px]">
              <a href={run.spec_url} target="_blank" rel="noopener noreferrer" className="hover:underline">{run.spec_title}</a>
            </h2>
            <span className="ctx-muted text-sm">
              {run.counts.done} of {run.total} done
            </span>
          </div>
          <div role="progressbar" aria-label="Requirements checked" aria-valuenow={run.judged} aria-valuemin={0} aria-valuemax={run.total} className="h-2 overflow-hidden rounded-full" style={{ background: "var(--ctx-chip)" }}>
            <div className="ctx-iri h-full transition-all" style={{ width: `${progress}%` }} />
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <span className="ctx-muted">{run.judged}/{run.total} checked</span>
            {(["done", "partial", "missing", "needs_human"] as const).map((k) => (
              <span key={k} style={{ color: STATUS[k].color }}>· {STATUS[k].label}: {run.counts[k]}</span>
            ))}
          </div>
          {(run.drifted > 0 || run.new_in_spec.length > 0) && (
            <p role="status" data-testid="drift-banner" className="text-sm" style={{ color: "var(--ctx-amber)" }}>
              {run.drifted > 0 && `${run.drifted} requirement${run.drifted === 1 ? "" : "s"} changed since this run. `}
              {run.new_in_spec.length > 0 && `${run.new_in_spec.length} new in the spec (${run.new_in_spec.map((n) => n.key).join(", ")}). `}
              Run coverage again to re-check.
            </p>
          )}
          {waiting && (
            <p role="status" className="ctx-muted text-sm">The model provider asked us to slow down. Continuing in 20 seconds; nothing is lost.</p>
          )}
          {!run.vector_search && (
            <p className="ctx-muted text-sm">Semantic search was unavailable for this run, so inferred matches come from keyword search only.</p>
          )}
          <ul className="flex flex-col gap-2.5">
            {run.requirements.map((r) => (
              <RequirementRow key={r.key} req={r} />
            ))}
          </ul>
        </section>
      )}
    </AppShell>
  );
}
