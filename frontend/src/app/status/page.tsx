"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSession } from "@/lib/useSession";
import { ApiError, listConnectors, workIngest, type ConnectorStatusResponse } from "@/lib/api";
import { AppShell, Loading, SourceBadge, STATUS_STYLE, StatusChip } from "@/components/ctx/shell";

const POLL_INTERVAL_MS = 3000;
const TERMINAL_STATUSES = new Set(["complete", "failed", "needs_reconnect"]);

const STATUS_LABEL: Record<ConnectorStatusResponse["status"], string> = {
  connected: "Connected, not yet ingested",
  ingesting: "Ingesting...",
  complete: "Complete",
  failed: "Failed",
  needs_reconnect: "Needs reconnect",
};

const PROGRESS: Record<ConnectorStatusResponse["status"], { width: string; bg: string }> = {
  connected: { width: "4%", bg: "#8e8ca3" },
  ingesting: { width: "62%", bg: "linear-gradient(90deg, #8a4fe0, #e8682e, #8a4fe0)" },
  complete: { width: "100%", bg: "linear-gradient(90deg, #1f9d63, #13b5b0, #1f9d63)" },
  failed: { width: "100%", bg: "#d9443f" },
  needs_reconnect: { width: "100%", bg: "#e8682e" },
};

const STAGES = [
  { n: "01", name: "Fetch", what: "Files, PRs, commits, issues, pages" },
  { n: "02", name: "Chunk", what: "Split into searchable pieces" },
  { n: "03", name: "Embed", what: "Voyage, paced to rate limits" },
  { n: "04", name: "Index", what: "Full-text + pgvector" },
];

export default function StatusPage() {
  const { token, loading } = useSession();
  const [connectors, setConnectors] = useState<ConnectorStatusResponse[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const [remaining, setRemaining] = useState<number | null>(null);

  useEffect(() => {
    if (!token) return;

    async function fetchOnce() {
      try {
        const result = await listConnectors(token!);
        setConnectors(result);
        setError(null);
        const allTerminalOrEmpty =
          result.length === 0 || result.every((c) => TERMINAL_STATUSES.has(c.status));
        if (allTerminalOrEmpty && pollRef.current) {
          clearInterval(pollRef.current);
          pollRef.current = null;
        }
      } catch (err) {
        setError(err instanceof ApiError ? err.message : "Failed to load connector status");
      }
    }

    fetchOnce();
    pollRef.current = setInterval(fetchOnce, POLL_INTERVAL_MS);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [token]);

  const anyIngesting = connectors?.some((c) => c.status === "ingesting") ?? false;

  // Ingestion advances only while this page asks it to (ADR-009): each call
  // runs one time-boxed step on the server. One call in flight at a time.
  useEffect(() => {
    if (!token || !anyIngesting) return;
    let cancelled = false;
    (async () => {
      while (!cancelled) {
        try {
          const step = await workIngest(token);
          if (cancelled) return;
          setRemaining(step.remaining_to_embed);
          setConnectors(await listConnectors(token));
          if (step.status === "idle" || step.status === "complete" || step.status === "failed") return;
        } catch (err) {
          if (!cancelled) setError(err instanceof ApiError ? err.message : "Ingestion step failed");
          return;
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token, anyIngesting]);

  if (loading) return <Loading />;


  return (
    <AppShell
      title="Ingestion"
      subtitle={`What ContextOS has read, and what it's still working through. Updates every ${POLL_INTERVAL_MS / 1000}s while running.`}
      aside={
        <div className="flex flex-col gap-2.5 px-2">
          <span className="ctx-label">Status key</span>
          {(Object.keys(STATUS_LABEL) as ConnectorStatusResponse["status"][]).map((s) => (
            <span key={s} className="flex items-center gap-2 text-[13px]">
              <span className="size-2.5 rounded-full" style={{ background: STATUS_STYLE[s].dot }} />
              {s === "connected" ? "Connected" : STATUS_LABEL[s].replace("...", "")}
            </span>
          ))}
        </div>
      }
    >
      <section className="ctx-glass flex flex-col gap-4 rounded-[28px] p-6">
        <h2 className="ctx-serif m-0 text-2xl">Pipeline</h2>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          {STAGES.map((s) => (
            <div
              key={s.n}
              className="ctx-field rounded-[18px] p-4"
              style={
                anyIngesting && s.n === "03"
                  ? {
                      background:
                        "linear-gradient(135deg, rgba(138,79,224,.22), rgba(232,104,46,.18))",
                    }
                  : undefined
              }
            >
              <span className="ctx-label">{s.n}</span>
              <div className="mt-1.5 font-semibold">{s.name}</div>
              <div className="ctx-muted mt-1 text-[13px]">{s.what}</div>
            </div>
          ))}
        </div>
      </section>

      {anyIngesting && (
        <p className="ctx-glass rounded-2xl px-5 py-3 text-sm" role="status">
          <span className="ctx-pulse font-semibold" style={{ color: "var(--ctx-violet)" }}>Ingesting</span>
          <span className="ctx-muted">
            {" "}— keep this page open while it runs.
            {remaining !== null && ` ${remaining} piece${remaining === 1 ? "" : "s"} left to embed.`}
          </span>
        </p>
      )}

      <section className="ctx-glass rounded-[28px] px-6 py-2">
        {error && (
          <p className="py-5 text-sm" style={{ color: "var(--ctx-coral)" }}>
            {error}
          </p>
        )}
        {connectors === null && !error && (
          <p className="ctx-muted py-5 text-sm">Loading connector status...</p>
        )}
        {connectors !== null && connectors.length === 0 && (
          <p className="ctx-muted py-5 text-sm">
            No connectors yet —{" "}
            <Link href="/connect" className="font-semibold" style={{ color: "var(--ctx-text)" }}>
              connect GitHub or Notion first
            </Link>
            .
          </p>
        )}
        {connectors?.map((c, i) => {
          // An error on an ingesting connector means an earlier attempt failed and a
          // retry is coming; on the very first attempt there is no error yet.
          const retrying =
            c.status === "ingesting" && (c.ingestion_attempts ?? 0) > 0 && !!c.error_message;
          return (
            <div
              key={c.connector_id}
              className="flex flex-wrap items-center gap-4 py-5"
              style={
                i < connectors.length - 1
                  ? { borderBottom: "1px solid var(--ctx-line)" }
                  : undefined
              }
            >
              <SourceBadge system={c.source_system} size={44} />
              <div className="flex-[1_1_220px]">
                <div className="font-semibold capitalize">{c.source_system}</div>
                {c.last_ingested_at && (
                  <div className="ctx-muted mt-0.5 text-[13px]">
                    Last ingested: {new Date(c.last_ingested_at).toLocaleString()}
                  </div>
                )}
                {retrying && (
                  <div className="ctx-muted mt-0.5 text-[13px]">
                    Retrying (attempt {c.ingestion_attempts} of {c.max_attempts})
                  </div>
                )}
                {c.status === "failed" &&
                  c.ingestion_attempts != null &&
                  c.max_attempts != null && (
                    <div className="mt-0.5 text-[13px]" style={{ color: "var(--ctx-coral)" }}>
                      Failed after {c.ingestion_attempts} of {c.max_attempts} attempts
                    </div>
                  )}
                {c.error_message && (
                  <div
                    className={`mt-0.5 text-[13px] ${retrying ? "ctx-muted" : ""}`}
                    style={retrying ? undefined : { color: "var(--ctx-coral)" }}
                  >
                    {c.error_message}
                  </div>
                )}
              </div>
              <div
                className="h-2 flex-[2_1_220px] overflow-hidden rounded-full"
                style={{ background: "var(--ctx-chip)" }}
              >
                <div
                  className="ctx-fill h-full rounded-full"
                  style={{ width: PROGRESS[c.status].width, background: PROGRESS[c.status].bg }}
                />
              </div>
              <StatusChip status={c.status} label={STATUS_LABEL[c.status]} />
            </div>
          );
        })}
      </section>
    </AppShell>
  );
}
