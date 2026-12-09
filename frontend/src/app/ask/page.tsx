"use client";

import { useState } from "react";
import Link from "next/link";
import { useSession } from "@/lib/useSession";
import { ApiError, askQuestion, type AskResponse, type Citation } from "@/lib/api";
import { AppShell, Loading } from "@/components/ctx/shell";

const ORIGIN_LABEL: Record<string, string> = {
  explicit: "Explicit link",
  "metadata-derived": "Metadata-derived",
  inferred: "Inferred (semantic match)",
};

// Color = how ContextOS knows it: solid indigo (explicit), violet (metadata), dashed amber (inferred).
const ORIGIN_STYLE: Record<string, React.CSSProperties> = {
  explicit: { color: "var(--ctx-indigo-text)", border: "1px solid currentColor" },
  "metadata-derived": { color: "var(--ctx-violet)", border: "1px solid currentColor" },
  inferred: { color: "var(--ctx-amber)", border: "1px dashed currentColor" },
};

const TYPE_LABEL: Record<Citation["artifact_type"], string> = {
  source_file: "source file",
  commit: "commit",
  pull_request: "pull request",
  issue: "issue",
  document: "document",
};

function sourceOf(c: Citation) {
  return c.artifact_type === "document" || c.source_url.includes("notion.")
    ? { name: "Notion", color: "var(--ctx-notion)" }
    : { name: "GitHub", color: "var(--ctx-github)" };
}

function shortTitle(url: string) {
  try {
    const u = new URL(url);
    const blob = u.pathname.split("/blob/");
    if (blob.length > 1) return blob[1].split("/").slice(1).join("/") || u.pathname;
    return u.pathname.replace(/^\//, "") || url;
  } catch {
    return url;
  }
}

export default function AskPage() {
  const { token, loading } = useSession();
  const [question, setQuestion] = useState("");
  const [notionDocUrl, setNotionDocUrl] = useState("");
  const [result, setResult] = useState<AskResponse | null>(null);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setAsking(true);
    setError(null);
    setResult(null);
    try {
      const response = await askQuestion(token, question, notionDocUrl || undefined);
      setResult(response);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to get an answer");
    } finally {
      setAsking(false);
    }
  }

  if (loading) return <Loading />;

  return (
    <AppShell
      title="Trace a doc to code"
      subtitle="Ask in plain words, or paste a Notion page to find the code that implements it."
      aside={
        <div className="flex flex-col gap-2.5 px-2">
          <span className="ctx-label">Searching</span>
          <span className="flex items-center gap-2 text-[13px]"><span className="size-2.5 rounded-[3px]" style={{ background: "var(--ctx-github)" }} />GitHub</span>
          <span className="flex items-center gap-2 text-[13px]"><span className="size-2.5 rounded-[3px]" style={{ background: "var(--ctx-notion)" }} />Notion</span>
        </div>
      }
    >
      <form onSubmit={handleAsk} className="ctx-glass flex flex-col gap-3.5 rounded-[28px] p-6">
        <label htmlFor="question" className="ctx-label">Question</label>
        <div className="flex flex-wrap items-center gap-3">
          <input
            id="question"
            required
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Where does ContextOS decide to abstain instead of answering?"
            className="ctx-field min-w-0 flex-[1_1_320px] rounded-[18px] px-4 py-4 text-base font-medium outline-none"
          />
          <button type="submit" disabled={asking} className="ctx-cta cursor-pointer rounded-full px-7 py-4 text-[15px] font-semibold disabled:opacity-60">
            {asking ? "Asking..." : "Ask"}
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label htmlFor="notion-doc-url" className="ctx-muted text-[13px]">Notion doc URL (optional)</label>
          <input
            id="notion-doc-url"
            value={notionDocUrl}
            onChange={(e) => setNotionDocUrl(e.target.value)}
            placeholder="https://notion.so/..."
            className="ctx-field ctx-mono min-w-0 flex-[1_1_260px] rounded-[14px] px-3.5 py-2.5 text-sm outline-none"
          />
        </div>
        {error && <p className="text-sm" style={{ color: "var(--ctx-coral)" }}>{error}</p>}
      </form>

      {asking && (
        <div className="ctx-glass flex items-center gap-3 rounded-[28px] p-6" role="status">
          <div aria-hidden="true" className="ctx-iri ctx-pulse size-6 rounded-full" />
          <span className="ctx-muted text-sm">Searching your sources and checking the evidence…</span>
        </div>
      )}

      {result && !result.abstained && (
        <div data-testid="answer-card" className="ctx-stagger grid grid-cols-1 gap-5 xl:grid-cols-5">
          <section className="ctx-glass flex flex-col gap-4 rounded-[28px] p-7 xl:col-span-3">
            <div className="flex items-center gap-2.5">
              <div aria-hidden="true" className="ctx-iri size-6 rounded-full" />
              <h2 className="ctx-serif m-0 text-[28px]">Answer</h2>
              {result.citations.length > 0 && (
                <span className="ml-auto rounded-full px-3 py-1.5 text-xs font-semibold" style={{ color: "var(--ctx-ok)", background: "var(--ctx-ok-bg)" }}>
                  Grounded in {result.citations.length} source{result.citations.length === 1 ? "" : "s"}
                </span>
              )}
            </div>
            <p className="text-base leading-relaxed whitespace-pre-line">{result.answer}</p>
          </section>

          {result.citations.length > 0 && (
            <section className="ctx-glass flex flex-col gap-3 rounded-[28px] p-6 xl:col-span-2">
              <p className="ctx-label">Citations</p>
              {result.citations.map((c, i) => {
                const src = sourceOf(c);
                return (
                  <a
                    key={c.artifact_id}
                    href={c.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="ctx-field flex flex-col gap-2 rounded-[18px] p-3.5 transition hover:-translate-y-0.5"
                  >
                    <div className="flex items-center gap-2">
                      <span className="grid size-[22px] place-items-center rounded-[7px] text-[11px] font-bold text-white" style={{ background: src.color }}>{i + 1}</span>
                      <span className="ctx-muted text-xs">{src.name} · {TYPE_LABEL[c.artifact_type] ?? c.artifact_type}</span>
                      <span className="ml-auto shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold" style={ORIGIN_STYLE[c.origin]}>
                        {ORIGIN_LABEL[c.origin] ?? c.origin}
                      </span>
                    </div>
                    <span className="ctx-mono text-[13px] leading-snug break-words">{shortTitle(c.source_url)}</span>
                  </a>
                );
              })}
            </section>
          )}
        </div>
      )}

      {result && result.abstained && (
        <section data-testid="answer-card" className="ctx-glass ctx-rise flex flex-wrap items-center gap-7 rounded-[28px] p-8">
          <div aria-hidden="true" className="size-28 rounded-full opacity-80" style={{ background: "radial-gradient(circle at 35% 35%, #fff, #b9b7c9 45%, #77758c 80%)", filter: "blur(2px)" }} />
          <div className="flex flex-[1_1_360px] flex-col gap-2.5">
            <h2 className="ctx-serif m-0 text-3xl">No confident answer</h2>
            <p className="ctx-muted text-[15px] leading-relaxed">{result.answer}</p>
            <p className="ctx-muted text-sm">Try naming a file or feature, paste the Notion page it comes from, or connect the tool where this was decided.</p>
            <Link href="/connect" className="mt-1.5 self-start rounded-full px-5 py-3 text-sm font-semibold" style={{ background: "var(--ctx-text)", color: "var(--ctx-bg)" }}>
              Connect another source
            </Link>
          </div>
        </section>
      )}
    </AppShell>
  );
}
