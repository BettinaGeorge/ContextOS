"use client";

import { useState } from "react";
import Link from "next/link";
import { useSession } from "@/lib/useSession";
import { ApiError, connectGithub, connectNotion, triggerIngest } from "@/lib/api";
import { AppShell, Loading, SourceBadge } from "@/components/ctx/shell";

type ConnectorState = { connectorId: string | null; status: string | null; error: string | null };

const fieldClass = "ctx-field rounded-[14px] px-3.5 py-3 text-sm outline-none";

export default function ConnectPage() {
  const { token, loading } = useSession();

  const [repo, setRepo] = useState("");
  const [githubToken, setGithubToken] = useState("");
  const [github, setGithub] = useState<ConnectorState>({ connectorId: null, status: null, error: null });

  const [notionToken, setNotionToken] = useState("");
  const [pageIds, setPageIds] = useState("");
  const [notion, setNotion] = useState<ConnectorState>({ connectorId: null, status: null, error: null });

  async function handleConnectGithub(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    try {
      const result = await connectGithub(token, repo, githubToken);
      setGithub({ connectorId: result.connector_id, status: result.status, error: null });
    } catch (err) {
      setGithub((s) => ({ ...s, error: err instanceof ApiError ? err.message : "Failed to connect" }));
    }
  }

  async function handleConnectNotion(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    try {
      const ids = pageIds.split(",").map((id) => id.trim()).filter(Boolean);
      const result = await connectNotion(token, notionToken, ids);
      setNotion({ connectorId: result.connector_id, status: result.status, error: null });
    } catch (err) {
      setNotion((s) => ({ ...s, error: err instanceof ApiError ? err.message : "Failed to connect" }));
    }
  }

  async function handleTriggerIngest(connectorState: ConnectorState, setState: (s: ConnectorState) => void) {
    if (!token || !connectorState.connectorId) return;
    try {
      const job = await triggerIngest(token, connectorState.connectorId);
      setState({ ...connectorState, status: `ingest ${job.status}`, error: null });
    } catch (err) {
      setState({ ...connectorState, error: err instanceof ApiError ? err.message : "Failed to trigger ingestion" });
    }
  }

  if (loading) return <Loading />;

  const step = github.connectorId || notion.connectorId ? 2 : 1;

  return (
    <AppShell
      title="Connect your sources"
      subtitle="ContextOS reads only what you choose. Tokens are encrypted at rest and never sent to the model."
    >
      <ol className="flex flex-wrap gap-2.5 px-1">
        {["Connect", "Choose what to read", "Ingest"].map((label, i) => (
          <li
            key={label}
            className="rounded-full px-4 py-2 text-[13px] font-medium"
            style={i + 1 === step ? { background: "var(--ctx-text)", color: "var(--ctx-bg)", fontWeight: 600 } : { background: "var(--ctx-chip)" }}
          >
            {i + 1} · {label}
          </li>
        ))}
      </ol>

      <div className="ctx-stagger grid grid-cols-1 gap-5 lg:grid-cols-2">
        <section className="ctx-glass relative flex flex-col gap-4 overflow-hidden rounded-[28px] p-7">
          <div aria-hidden="true" className="absolute -top-16 -right-16 size-52 rounded-full opacity-55" style={{ background: "radial-gradient(circle, #3d3fd8, transparent 70%)", filter: "blur(18px)" }} />
          <div className="relative flex items-center gap-3.5">
            <SourceBadge system="github" size={48} />
            <div>
              <h2 className="ctx-serif m-0 text-[30px] leading-none">GitHub</h2>
              <span className="ctx-muted text-[13px]">One repository per workspace</span>
            </div>
          </div>
          {!github.connectorId ? (
            <form onSubmit={handleConnectGithub} className="relative flex flex-col gap-3">
              <label htmlFor="repo" className="text-[13px] font-medium">Repository (owner/name)</label>
              <input id="repo" required value={repo} onChange={(e) => setRepo(e.target.value)} placeholder="acme/widgets" className={`${fieldClass} ctx-mono`} />
              <label htmlFor="gh-token" className="text-[13px] font-medium">Personal access token</label>
              <input id="gh-token" type="password" required value={githubToken} onChange={(e) => setGithubToken(e.target.value)} className={fieldClass} />
              <button type="submit" className="mt-1 cursor-pointer self-start rounded-full px-6 py-3 text-sm font-semibold text-white" style={{ background: "var(--ctx-github)" }}>Connect</button>
              {github.error && <p className="text-sm" style={{ color: "var(--ctx-coral)" }}>{github.error}</p>}
            </form>
          ) : (
            <div className="relative flex flex-col gap-3">
              <p className="text-sm font-semibold" style={{ color: "var(--ctx-ok)" }}>● Status: {github.status}</p>
              <div className="flex flex-wrap gap-2.5">
                <button type="button" onClick={() => handleTriggerIngest(github, setGithub)} className="cursor-pointer rounded-full px-6 py-3 text-sm font-semibold text-white" style={{ background: "var(--ctx-github)" }}>Start ingestion</button>
                <Link href="/status" className="ctx-field rounded-full px-5 py-3 text-sm font-medium">View progress</Link>
              </div>
              {github.error && <p className="text-sm" style={{ color: "var(--ctx-coral)" }}>{github.error}</p>}
            </div>
          )}
        </section>

        <section className="ctx-glass relative flex flex-col gap-4 overflow-hidden rounded-[28px] p-7">
          <div aria-hidden="true" className="absolute -top-16 -right-16 size-52 rounded-full opacity-55" style={{ background: "radial-gradient(circle, #e8682e, transparent 70%)", filter: "blur(18px)" }} />
          <div className="relative flex items-center gap-3.5">
            <SourceBadge system="notion" size={48} />
            <div>
              <h2 className="ctx-serif m-0 text-[30px] leading-none">Notion</h2>
              <span className="ctx-muted text-[13px]">Selected pages only</span>
            </div>
          </div>
          {!notion.connectorId ? (
            <form onSubmit={handleConnectNotion} className="relative flex flex-col gap-3">
              <label htmlFor="notion-token" className="text-[13px] font-medium">Integration token</label>
              <input id="notion-token" type="password" required value={notionToken} onChange={(e) => setNotionToken(e.target.value)} className={fieldClass} />
              <label htmlFor="page-ids" className="text-[13px] font-medium">Page IDs</label>
              <input id="page-ids" required value={pageIds} onChange={(e) => setPageIds(e.target.value)} placeholder="page-id-1, page-id-2" className={`${fieldClass} ctx-mono`} />
              <button type="submit" className="mt-1 cursor-pointer self-start rounded-full px-6 py-3 text-sm font-semibold text-white" style={{ background: "var(--ctx-notion)" }}>Connect</button>
              {notion.error && <p className="text-sm" style={{ color: "var(--ctx-coral)" }}>{notion.error}</p>}
            </form>
          ) : (
            <div className="relative flex flex-col gap-3">
              <p className="text-sm font-semibold" style={{ color: "var(--ctx-ok)" }}>● Status: {notion.status}</p>
              <div className="flex flex-wrap gap-2.5">
                <button type="button" onClick={() => handleTriggerIngest(notion, setNotion)} className="cursor-pointer rounded-full px-6 py-3 text-sm font-semibold text-white" style={{ background: "var(--ctx-notion)" }}>Start ingestion</button>
                <Link href="/status" className="ctx-field rounded-full px-5 py-3 text-sm font-medium">View progress</Link>
              </div>
              {notion.error && <p className="text-sm" style={{ color: "var(--ctx-coral)" }}>{notion.error}</p>}
            </div>
          )}
        </section>
      </div>

      <div className="flex items-baseline justify-between px-1">
        <h2 className="ctx-serif m-0 text-[26px]">Coming next</h2>
        <span className="ctx-muted text-[13px]">Each source keeps its own color everywhere</span>
      </div>
      <div className="ctx-stagger grid grid-cols-1 gap-5 md:grid-cols-3">
        {[
          { k: "jira", name: "Jira", what: "Tickets → PRs", bg: "#0b8585" },
          { k: "figma", name: "Figma", what: "Designs → components", bg: "#c2367f" },
          { k: "slack", name: "Slack", what: "Decisions → code", bg: "#1f7a4d" },
        ].map((s) => (
          <div key={s.k} className="flex items-center gap-3.5 rounded-[22px] border border-dashed p-5" style={{ borderColor: "var(--ctx-border)", background: "var(--ctx-chip)" }}>
            <div aria-hidden="true" className="grid size-10 place-items-center rounded-xl font-bold text-white" style={{ background: s.bg }}>{s.name[0]}</div>
            <div><div className="font-semibold">{s.name}</div><div className="ctx-muted text-[13px]">{s.what}</div></div>
          </div>
        ))}
      </div>
    </AppShell>
  );
}
