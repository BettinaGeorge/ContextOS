"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useSession } from "@/lib/useSession";
import { isSupabaseConfigured } from "@/lib/supabase";
import {
  ApiError,
  createWorkspace,
  getMe,
  listConnectors,
  type ConnectorStatusResponse,
  type Workspace,
} from "@/lib/api";
import {
  AppShell,
  Loading,
  Logo,
  Orbs,
  RiseWords,
  SourceBadge,
  StatusChip,
  ThemeToggle,
} from "@/components/ctx/shell";

const STATUS_LABEL: Record<ConnectorStatusResponse["status"], string> = {
  connected: "Connected",
  ingesting: "Ingesting",
  complete: "Complete",
  failed: "Failed",
  needs_reconnect: "Needs reconnect",
};

export default function WorkspacePage() {
  const { session, loading, token, signInWithEmail, signOut } = useSession();
  const [email, setEmail] = useState("");
  const [magicLinkSent, setMagicLinkSent] = useState(false);
  const [workspaceId, setWorkspaceId] = useState<string | null | undefined>(undefined);
  const [workspaceName, setWorkspaceName] = useState("");
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [meError, setMeError] = useState<string | null>(null);
  const [connectors, setConnectors] = useState<ConnectorStatusResponse[] | null>(null);

  function fetchMe(currentToken: string) {
    getMe(currentToken)
      .then((me) => {
        setWorkspaceId(me.workspace_id);
        setMeError(null);
      })
      .catch((err: unknown) =>
        setMeError(err instanceof ApiError ? err.message : "Failed to load account"),
      );
  }

  useEffect(() => {
    if (!token) return;
    fetchMe(token);
  }, [token]);

  useEffect(() => {
    if (!token || typeof workspaceId !== "string") return;
    listConnectors(token)
      .then(setConnectors)
      .catch(() => setConnectors([]));
  }, [token, workspaceId]);

  async function handleSignIn(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!isSupabaseConfigured) {
      setError("Supabase isn't configured yet — set real values in frontend/.env.local.");
      return;
    }
    try {
      const { error: signInError } = await signInWithEmail(email);
      if (signInError) {
        setError(signInError.message);
        return;
      }
      setMagicLinkSent(true);
    } catch {
      // supabase-js throws (rather than resolving with an error field) on a
      // network-level failure, e.g. an unreachable/placeholder project URL.
      setError("Couldn't reach the authentication service. Check the Supabase configuration.");
    }
  }

  async function handleCreateWorkspace(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setCreating(true);
    setError(null);
    try {
      const workspace: Workspace = await createWorkspace(token, workspaceName);
      setWorkspaceId(workspace.id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create workspace");
    } finally {
      setCreating(false);
    }
  }

  if (loading) return <Loading />;

  if (!session) {
    return (
      <div className="relative flex min-h-screen flex-col p-8">
        <Orbs variant="hero" />
        <header className="relative flex items-center justify-between">
          <Logo size={30} />
          <ThemeToggle />
        </header>
        <div className="relative flex flex-1 flex-wrap items-center justify-center gap-7 py-10">
          <section className="ctx-glass ctx-rise flex flex-[0_1_420px] flex-col gap-4 rounded-[32px] p-9">
            <h1 className="ctx-serif m-0 text-[40px] leading-none">Sign in</h1>
            <p className="ctx-muted text-[15px] leading-relaxed">
              {magicLinkSent
                ? "Check your email for a sign-in link."
                : "Pick up where your codebase left off."}
            </p>
            {!isSupabaseConfigured && (
              <p className="rounded-2xl px-4 py-3 text-sm" style={{ background: "rgba(201,138,11,.12)", color: "var(--ctx-amber)" }}>
                Supabase isn&apos;t configured yet — sign-in will not work until real values are set in{" "}
                <code>frontend/.env.local</code>.
              </p>
            )}
            {!magicLinkSent && (
              <form onSubmit={handleSignIn} className="flex flex-col gap-3">
                <label htmlFor="email" className="text-[13px] font-medium">Email</label>
                <input
                  id="email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@company.com"
                  className="ctx-field rounded-2xl px-4 py-3.5 text-[15px] outline-none"
                />
                <button
                  type="submit"
                  disabled={!isSupabaseConfigured}
                  className="ctx-cta mt-1 flex cursor-pointer items-center justify-between rounded-2xl px-5 py-3.5 text-[15px] font-semibold disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Send magic link
                  <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M5 12h14M13 6l6 6-6 6" /></svg>
                </button>
                {error && <p className="text-sm" style={{ color: "var(--ctx-coral)" }}>{error}</p>}
              </form>
            )}
          </section>
          <section className="ctx-glass ctx-rise flex flex-[0_1_460px] flex-col gap-5 rounded-[32px] p-8" style={{ animationDelay: ".12s" }}>
            <div className="ctx-label flex justify-between"><span>Sources: GitHub · Notion</span><span>Mode: evidence-first</span></div>
            <div className="h-px" style={{ background: "var(--ctx-line)" }} />
            <RiseWords as="h2" text="Context, with receipts." className="ctx-serif m-0 text-[64px] leading-[0.95]" />
            <p className="ctx-muted text-[15px] leading-relaxed">
              Connect your repo and docs. Ask how anything works. Every answer shows exactly where it
              came from, and says so when it doesn&apos;t know.
            </p>
            <div className="flex flex-wrap gap-2 text-xs font-semibold text-white">
              <span className="rounded-full px-3 py-1.5" style={{ background: "#3d3fd8" }}>Cited answers</span>
              <span className="rounded-full px-3 py-1.5" style={{ background: "#7a3fd0" }}>Fact vs. inference</span>
              <span className="rounded-full px-3 py-1.5" style={{ background: "#d45a1f" }}>Honest abstention</span>
            </div>
          </section>
        </div>
      </div>
    );
  }

  const firstName = session.user.email?.split("@")[0] ?? "there";

  return (
    <AppShell
      title={`Welcome back, ${firstName}`}
      subtitle="Trace any doc, ticket or decision to the code behind it, with sources."
      onSignOut={signOut}
    >
      {workspaceId === undefined && !meError && <p className="ctx-muted text-sm">Loading workspace...</p>}

      {meError && (
        <div className="ctx-glass flex flex-wrap items-center gap-3 rounded-3xl p-5">
          <p className="text-sm" style={{ color: "var(--ctx-coral)" }}>{meError}</p>
          <button type="button" onClick={() => token && fetchMe(token)} className="ctx-field cursor-pointer rounded-full px-4 py-2 text-sm font-medium">
            Retry
          </button>
        </div>
      )}

      {workspaceId === null && (
        <form onSubmit={handleCreateWorkspace} className="ctx-glass flex max-w-xl flex-col gap-4 rounded-[28px] p-7">
          <h2 className="ctx-serif m-0 text-[30px]">Create your workspace</h2>
          <label htmlFor="workspace-name" className="text-[13px] font-medium">Workspace name</label>
          <input
            id="workspace-name"
            required
            value={workspaceName}
            onChange={(e) => setWorkspaceName(e.target.value)}
            placeholder="My Workspace"
            className="ctx-field rounded-2xl px-4 py-3.5 text-[15px] outline-none"
          />
          <button type="submit" disabled={creating} className="ctx-cta cursor-pointer self-start rounded-full px-6 py-3 text-sm font-semibold disabled:opacity-60">
            {creating ? "Creating..." : "Create workspace"}
          </button>
          {error && <p className="text-sm" style={{ color: "var(--ctx-coral)" }}>{error}</p>}
        </form>
      )}

      {typeof workspaceId === "string" && (
        <>
          <div className="ctx-stagger grid grid-cols-1 gap-5 lg:grid-cols-3">
            <section className="ctx-glass relative flex min-h-[260px] flex-col justify-between gap-6 overflow-hidden rounded-[28px] p-8 lg:col-span-2">
              <div
                aria-hidden="true"
                className="ctx-iri absolute -top-10 -right-10 size-80 rounded-full opacity-90"
                style={{ background: "radial-gradient(circle at 35% 35%, #fff 0%, #9da2ff 18%, #3d3fd8 42%, #e8682e 78%, transparent 80%)", filter: "blur(8px)" }}
              />
              <div className="relative max-w-md">
                <span className="ctx-label">Workflow</span>
                <h2 className="ctx-serif mt-2 mb-2.5 text-[40px] leading-[1.05]">Trace a spec to code</h2>
                <p className="ctx-muted text-[15px] leading-relaxed">
                  Paste a Notion page or ask in plain words. Every answer cites its sources, and
                  ContextOS says so when the evidence isn&apos;t strong enough.
                </p>
              </div>
              <div className="relative flex flex-wrap gap-2.5">
                <Link href="/ask" className="rounded-full px-5 py-3 text-sm font-semibold" style={{ background: "var(--ctx-text)", color: "var(--ctx-bg)" }}>Ask a question</Link>
                <Link href="/connect" className="ctx-field rounded-full px-5 py-3 text-sm font-medium">Add a source</Link>
              </div>
            </section>

            <section className="ctx-glass flex flex-col gap-3.5 rounded-[28px] p-6">
              <h2 className="ctx-serif m-0 text-2xl">How to read the colors</h2>
              <p className="ctx-muted text-[13px]">Each citation shows how ContextOS knows it.</p>
              <div className="flex items-center gap-2.5 text-sm"><span className="size-3 rounded-full" style={{ background: "#3d3fd8" }} /><b className="font-semibold">Explicit</b><span className="ctx-muted">a direct link</span></div>
              <div className="flex items-center gap-2.5 text-sm"><span className="size-3 rounded-full" style={{ background: "#8a4fe0" }} /><b className="font-semibold">Metadata</b><span className="ctx-muted">shared IDs, paths</span></div>
              <div className="flex items-center gap-2.5 text-sm"><span className="size-2.5 rounded-full border-2 border-dashed" style={{ borderColor: "#c98a0b" }} /><b className="font-semibold">Inferred</b><span className="ctx-muted">likely, not proven</span></div>
            </section>
          </div>

          <div className="flex items-baseline justify-between px-1">
            <h2 className="ctx-serif m-0 text-[26px]">Connected sources</h2>
            <Link href="/connect" className="ctx-muted text-sm">Manage</Link>
          </div>
          <div className="ctx-stagger grid grid-cols-1 gap-5 md:grid-cols-3">
            {connectors === null && <p className="ctx-muted text-sm">Loading sources...</p>}
            {connectors?.length === 0 && (
              <Link href="/connect" className="ctx-glass rounded-3xl p-6 text-sm md:col-span-3">
                No sources yet. <span className="font-semibold">Connect GitHub or Notion →</span>
              </Link>
            )}
            {connectors?.map((c) => (
              <Link key={c.connector_id} href="/status" className="ctx-glass flex flex-col gap-3.5 rounded-3xl p-5">
                <div className="flex items-center justify-between">
                  <SourceBadge system={c.source_system} />
                  <StatusChip status={c.status} label={STATUS_LABEL[c.status]} />
                </div>
                <div className="text-[15px] font-semibold capitalize">{c.source_system}</div>
                {c.last_ingested_at && (
                  <div className="ctx-muted text-[13px]">Last ingested {new Date(c.last_ingested_at).toLocaleString()}</div>
                )}
              </Link>
            ))}
            {connectors !== null && connectors.length > 0 && (
              <div className="flex flex-col gap-3.5 rounded-3xl border border-dashed p-5 opacity-80" style={{ borderColor: "var(--ctx-border)", background: "var(--ctx-chip)" }}>
                <SourceBadge system="jira" />
                <div><div className="text-[15px] font-semibold">Jira</div><div className="ctx-muted mt-1 text-[13px]">Coming next: link tickets to the PRs that close them.</div></div>
              </div>
            )}
          </div>
        </>
      )}
    </AppShell>
  );
}
