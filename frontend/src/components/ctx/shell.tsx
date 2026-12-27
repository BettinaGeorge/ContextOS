"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useSyncExternalStore } from "react";

export function Orbs({ variant = "default" }: { variant?: "default" | "hero" }) {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 overflow-hidden">
      {variant === "hero" ? (
        <>
          <div className="ctx-orb" style={{ width: 760, height: 760, top: -120, right: -120, background: "radial-gradient(circle at 40% 35%, #2c2fb8, #5b4fe0 35%, #e8682e 70%, transparent 74%)" }} />
          <div className="ctx-orb" style={{ width: 420, height: 420, bottom: -140, left: -80, background: "radial-gradient(circle, #13b5b0, transparent 70%)" }} />
        </>
      ) : (
        <>
          <div className="ctx-orb" style={{ width: 520, height: 520, top: -160, right: "8%", background: "radial-gradient(circle at 30% 30%, #4b4fe8, #8a4fe0 45%, transparent 70%)" }} />
          <div className="ctx-orb" style={{ width: 460, height: 460, bottom: -180, left: "22%", background: "radial-gradient(circle at 60% 40%, #f08a3c, #e8682e 40%, transparent 70%)" }} />
          <div className="ctx-orb" style={{ width: 300, height: 300, top: "40%", right: -80, background: "radial-gradient(circle, #13b5b0, transparent 70%)" }} />
        </>
      )}
    </div>
  );
}

export function RiseWords({ text, className, as: Tag = "h1" }: { text: string; className?: string; as?: "h1" | "h2" }) {
  return (
    <Tag className={className} aria-label={text}>
      {text.split(" ").map((word, i) => (
        <span key={i} aria-hidden="true">
          <span className="ctx-word" style={{ animationDelay: `${0.1 + i * 0.06}s` }}>{word}</span>
          {i < text.split(" ").length - 1 ? " " : ""}
        </span>
      ))}
    </Tag>
  );
}

export function Logo({ size = 28 }: { size?: number }) {
  return (
    <div className="flex items-center gap-2.5">
      <div aria-hidden="true" className="ctx-iri rounded-full" style={{ width: size, height: size }} />
      <span className="ctx-serif" style={{ fontSize: size * 0.86 }}>
        Context<i>OS</i>
      </span>
    </div>
  );
}

function subscribeTheme(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => observer.disconnect();
}

export function ThemeToggle() {
  // Reads the theme straight from the <html> class (set before paint by the
  // layout script), so every toggle on the page stays in sync.
  const dark = useSyncExternalStore(subscribeTheme, () => document.documentElement.classList.contains("dark"), () => false);
  function toggle() {
    const next = !dark;
    document.documentElement.classList.toggle("dark", next);
    try {
      localStorage.setItem("ctx-theme", next ? "dark" : "light");
    } catch {
      // storage can be unavailable (private mode); the toggle still works for this visit
    }
  }
  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
      className="ctx-glass grid size-11 shrink-0 cursor-pointer place-items-center rounded-full"
    >
      {dark ? (
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></svg>
      ) : (
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" /></svg>
      )}
    </button>
  );
}

const NAV = [
  { href: "/", label: "Home" },
  { href: "/ask", label: "Ask" },
  { href: "/coverage", label: "Coverage" },
  { href: "/connect", label: "Sources" },
  { href: "/status", label: "Ingestion" },
];

export function AppShell({
  title,
  subtitle,
  aside,
  onSignOut,
  children,
}: {
  title: string;
  subtitle?: string;
  aside?: React.ReactNode;
  onSignOut?: () => void;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  return (
    <div className="relative min-h-screen p-5">
      <Orbs />
      <div className="relative flex flex-wrap items-start gap-5">
        <nav aria-label="Main" className="ctx-glass ctx-rise flex flex-[1_1_220px] flex-col gap-7 rounded-[28px] px-4 py-6">
          <div className="px-2"><Logo /></div>
          <div className="flex flex-col gap-1">
            {NAV.map((item) => {
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`rounded-2xl px-3.5 py-3 text-sm ${active ? "font-semibold" : "ctx-muted hover:opacity-80"}`}
                  style={active ? { background: "var(--ctx-active)" } : undefined}
                >
                  {item.label}
                </Link>
              );
            })}
          </div>
          {aside}
          {onSignOut && (
            <button type="button" onClick={onSignOut} className="ctx-muted mt-auto cursor-pointer self-start px-3.5 text-sm hover:opacity-80">
              Sign out
            </button>
          )}
        </nav>
        <main className="ctx-stagger flex min-w-0 flex-[999_1_560px] flex-col gap-5">
          <header className="flex flex-wrap items-center justify-between gap-4 px-1 py-2">
            <div>
              <RiseWords text={title} className="ctx-serif m-0 text-[48px] leading-none" />
              {subtitle && <p className="ctx-muted mt-2 text-[15px]">{subtitle}</p>}
            </div>
            <ThemeToggle />
          </header>
          {children}
        </main>
      </div>
    </div>
  );
}

const SOURCE_COLOR: Record<string, string> = { github: "var(--ctx-github)", notion: "var(--ctx-notion)", jira: "var(--ctx-jira)" };

export function SourceBadge({ system, size = 40 }: { system: string; size?: number }) {
  const bg = SOURCE_COLOR[system] ?? "var(--ctx-muted)";
  return (
    <div
      aria-hidden="true"
      className="grid shrink-0 place-items-center rounded-xl font-semibold text-white"
      style={{ width: size, height: size, background: bg, fontSize: size * 0.45 }}
    >
      {system === "github" ? (
        <svg width={size * 0.5} height={size * 0.5} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><circle cx="6" cy="6" r="2.5" /><circle cx="6" cy="18" r="2.5" /><circle cx="18" cy="9" r="2.5" /><path d="M6 8.5v7M18 11.5c0 3-3 3.5-9.5 5" /></svg>
      ) : (
        system.charAt(0).toUpperCase()
      )}
    </div>
  );
}

export const STATUS_STYLE: Record<string, { color: string; bg: string; dot: string }> = {
  connected: { color: "var(--ctx-muted)", bg: "var(--ctx-chip)", dot: "#8e8ca3" },
  ingesting: { color: "var(--ctx-violet)", bg: "rgba(138,79,224,.14)", dot: "#8a4fe0" },
  complete: { color: "var(--ctx-ok)", bg: "var(--ctx-ok-bg)", dot: "#1f9d63" },
  needs_reconnect: { color: "var(--ctx-amber)", bg: "rgba(232,104,46,.12)", dot: "#e8682e" },
  failed: { color: "var(--ctx-coral)", bg: "rgba(217,68,63,.12)", dot: "#d9443f" },
};

export function StatusChip({ status, label }: { status: string; label: string }) {
  const s = STATUS_STYLE[status] ?? STATUS_STYLE.connected;
  return (
    <span
      className={`shrink-0 rounded-full px-3 py-1.5 text-xs font-semibold ${status === "ingesting" ? "ctx-pulse" : ""}`}
      style={{ color: s.color, background: s.bg }}
    >
      {label}
    </span>
  );
}

export function Loading() {
  return (
    <div className="relative grid min-h-screen place-items-center">
      <Orbs />
      <div className="ctx-iri ctx-pulse relative size-10 rounded-full" role="status" aria-label="Loading" />
    </div>
  );
}
