"use client";

import React, { useEffect, useState, useSyncExternalStore } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BookOpen,
  Compass,
  FlaskConical,
  FileText,
  GitBranch,
  KeyRound,
  Lock,
  Menu,
  Scale,
  Settings,
  Sparkles,
  SunMedium,
  Moon,
  Unlock,
  X,
} from "lucide-react";
import {
  ApiProblemError,
  refreshSession,
  unlockWithBootstrapToken,
  useSessionUnlocked,
  type HealthSummary,
} from "@/lib/api";

const NAV_ITEMS = [
  { href: "/", label: "Launchpad", icon: Compass },
  { href: "/workspace/", label: "Mission control", icon: Activity },
  { href: "/library/", label: "Literature vault", icon: BookOpen },
  { href: "/evidence/", label: "Evidence atlas", icon: Sparkles },
  { href: "/experiments/", label: "Experiment lab", icon: FlaskConical },
  { href: "/manuscript/", label: "Manuscript studio", icon: FileText },
  { href: "/review/", label: "Review tribunal", icon: Scale },
  { href: "/memory/", label: "Mnemosyne", icon: GitBranch },
  { href: "/settings/", label: "System control", icon: Settings },
] as const;

function subscribeReducedMotion(onStoreChange: () => void): () => void {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return () => {};
  }
  const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
  mq.addEventListener("change", onStoreChange);
  return () => mq.removeEventListener("change", onStoreChange);
}

function getReducedMotionSnapshot(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function subscribeTheme(onStoreChange: () => void): () => void {
  if (typeof window === "undefined") {
    return () => {};
  }
  window.addEventListener("aether-theme-change", onStoreChange);
  window.addEventListener("storage", onStoreChange);
  return () => {
    window.removeEventListener("aether-theme-change", onStoreChange);
    window.removeEventListener("storage", onStoreChange);
  };
}

function getThemeSnapshot(): "dark" | "light" {
  if (typeof window === "undefined") {
    return "dark";
  }
  return window.localStorage.getItem("aether-theme") === "light" ? "light" : "dark";
}

function setPersistedTheme(next: "dark" | "light"): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem("aether-theme", next);
  window.dispatchEvent(new Event("aether-theme-change"));
}

export function AetherShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const theme = useSyncExternalStore<"dark" | "light">(
    subscribeTheme,
    getThemeSnapshot,
    () => "dark",
  );
  const systemReducedMotion = useSyncExternalStore(
    subscribeReducedMotion,
    getReducedMotionSnapshot,
    () => false,
  );
  const [effectsOverride, setEffectsOverride] = useState<"full" | "low" | null>(null);
  const effects: "full" | "low" = effectsOverride ?? (systemReducedMotion ? "low" : "full");
  const [mobileDrawerPath, setMobileDrawerPath] = useState<string | null>(null);
  const mobileNavOpen = mobileDrawerPath !== null && mobileDrawerPath === pathname;
  const [health, setHealth] = useState<HealthSummary | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const unlocked = useSessionUnlocked();
  const [unlockOpen, setUnlockOpen] = useState<boolean>(false);
  const [bootstrapInput, setBootstrapInput] = useState<string>("");
  const [unlockError, setUnlockError] = useState<string | null>(null);
  const [unlockBusy, setUnlockBusy] = useState<boolean>(false);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    document.documentElement.dataset.effects = effects;
    if (typeof window !== "undefined" && effectsOverride !== null) {
      window.localStorage.setItem("aether-effects", effectsOverride);
    }
  }, [effects, effectsOverride]);

  useEffect(() => {
    refreshSession().catch(() => {});
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/v1/health", { signal: controller.signal })
      .then(async (res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`);
        }
        return (await res.json()) as HealthSummary;
      })
      .then((data) => {
        setHealth(data);
        setHealthError(null);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setHealthError("API offline (static preview)");
      });
    return () => controller.abort();
  }, []);

  async function handleUnlockSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!bootstrapInput.trim()) {
      setUnlockError("Enter bootstrap token from projects/.runtime/bootstrap.token.");
      return;
    }
    setUnlockBusy(true);
    setUnlockError(null);
    try {
      await unlockWithBootstrapToken(bootstrapInput);
      setBootstrapInput("");
      setUnlockOpen(false);
    } catch (err: unknown) {
      setUnlockError(err instanceof ApiProblemError ? err.message : "Failed to unlock session.");
    } finally {
      setUnlockBusy(false);
    }
  }

  return (
    <div
      data-testid="aether-shell"
      className="min-h-screen flex bg-[var(--bg)] text-[var(--text)]"
    >
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-[var(--surface-raised)] focus:px-3 focus:py-2 focus:text-sm"
      >
        Skip to main workspace
      </a>

      <aside
        aria-label="Primary navigation"
        className="hidden md:flex w-[232px] shrink-0 border-r border-[var(--border)] bg-[var(--surface)] flex-col justify-between p-4"
      >
        <div>
          <div className="mb-6 flex items-center gap-2.5 px-2">
            <span
              aria-hidden="true"
              className="inline-block h-2.5 w-2.5 rounded-full bg-[var(--accent)] shadow-[0_0_12px_var(--accent)]"
            />
            <div>
              <div className="font-mono text-xs uppercase tracking-[0.2em] text-[var(--accent)]">
                AETHER
              </div>
              <div className="text-[11px] text-[var(--muted)]">
                Observatory of Knowledge
              </div>
            </div>
          </div>

          <nav className="space-y-1">
            {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
              const active =
                href === "/"
                  ? pathname === "/"
                  : pathname?.startsWith(href.replace(/\/$/, ""));
              return (
                <Link
                  key={href}
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={`flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors ${
                    active
                      ? "bg-[var(--surface-raised)] text-[var(--text)] border border-[var(--border)]"
                      : "text-[var(--muted)] hover:bg-[var(--surface-raised)]/60 hover:text-[var(--text)]"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0 text-[var(--accent)]" />
                  <span>{label}</span>
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="border-t border-[var(--border)] pt-3 space-y-2 text-xs font-mono text-[var(--muted)]">
          <div className="flex items-center justify-between">
            <span>API</span>
            <span
              className={
                health?.status === "ok"
                  ? "text-[var(--success)]"
                  : "text-[var(--warning)]"
              }
            >
              {health ? `${health.status} · v${health.release_version}` : healthError ?? "checking"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span>Worker</span>
            <span
              className={
                health?.worker_status === "online"
                  ? "text-[var(--success)]"
                  : "text-[var(--muted)]"
              }
            >
              {health?.worker_status ?? "offline"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span>Session</span>
            <span className={unlocked ? "text-[var(--success)]" : "text-[var(--warning)]"}>
              {unlocked ? "unlocked" : "locked"}
            </span>
          </div>
        </div>
      </aside>

      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 flex md:hidden" role="dialog" aria-modal="true" aria-label="Mobile navigation drawer">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-xs"
            onClick={() => setMobileDrawerPath(null)}
          />
          <nav
            aria-label="Mobile navigation"
            className="relative z-10 flex w-[264px] max-w-[85vw] flex-col justify-between border-r border-[var(--border)] bg-[var(--surface)] p-4 shadow-[var(--shadow)]"
          >
            <div>
              <div className="mb-5 flex items-center justify-between px-2">
                <div className="flex items-center gap-2.5">
                  <span
                    aria-hidden="true"
                    className="inline-block h-2.5 w-2.5 rounded-full bg-[var(--accent)] shadow-[0_0_12px_var(--accent)]"
                  />
                  <div>
                    <div className="font-mono text-xs uppercase tracking-[0.2em] text-[var(--accent)]">
                      AETHER
                    </div>
                    <div className="text-[11px] text-[var(--muted)]">Observatory</div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileDrawerPath(null)}
                  aria-label="Close navigation menu"
                  className="rounded-md border border-[var(--border)] bg-[var(--surface-raised)] p-1.5 text-[var(--text)]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="space-y-1">
                {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
                  const active =
                    href === "/"
                      ? pathname === "/"
                      : pathname?.startsWith(href.replace(/\/$/, ""));
                  return (
                    <Link
                      key={href}
                      href={href}
                      aria-current={active ? "page" : undefined}
                      onClick={() => setMobileDrawerPath(null)}
                      className={`flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm transition-colors ${
                        active
                          ? "bg-[var(--surface-raised)] text-[var(--text)] border border-[var(--border)]"
                          : "text-[var(--muted)] hover:bg-[var(--surface-raised)]/60 hover:text-[var(--text)]"
                      }`}
                    >
                      <Icon className="h-4 w-4 shrink-0 text-[var(--accent)]" />
                      <span>{label}</span>
                    </Link>
                  );
                })}
              </div>
            </div>
            <div className="border-t border-[var(--border)] pt-3 space-y-1.5 text-xs font-mono text-[var(--muted)]">
              <div className="flex items-center justify-between">
                <span>API</span>
                <span className={health?.status === "ok" ? "text-[var(--success)]" : "text-[var(--warning)]"}>
                  {health ? `${health.status} · v${health.release_version}` : healthError ?? "checking"}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span>Session</span>
                <span className={unlocked ? "text-[var(--success)]" : "text-[var(--warning)]"}>
                  {unlocked ? "unlocked" : "locked"}
                </span>
              </div>
            </div>
          </nav>
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="min-h-14 border-b border-[var(--border)] bg-[var(--surface)]/80 px-4 sm:px-6 py-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileDrawerPath(pathname ?? "/")}
              aria-label="Open navigation menu"
              aria-expanded={mobileNavOpen}
              className="md:hidden inline-flex items-center justify-center rounded-md border border-[var(--border)] bg-[var(--surface-raised)] p-1.5 text-[var(--text)] hover:border-[var(--accent)]"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="truncate font-mono text-xs uppercase tracking-[0.14em] text-[var(--muted)]">
              Local Research Workbench · Observatory
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setUnlockOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface-raised)] px-2.5 py-1.5 text-xs text-[var(--text)] hover:border-[var(--accent)]"
            >
              {unlocked ? (
                <>
                  <Unlock className="h-3.5 w-3.5 text-[var(--success)]" />
                  <span>Session unlocked</span>
                </>
              ) : (
                <>
                  <Lock className="h-3.5 w-3.5 text-[var(--warning)]" />
                  <span>Unlock session</span>
                </>
              )}
            </button>
            <button
              type="button"
              onClick={() => setEffectsOverride(effects === "full" ? "low" : "full")}
              aria-pressed={effects === "low"}
              aria-label={effects === "low" ? "Low effects — switch to full effects" : "Full effects — switch to low effects"}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface-raised)] px-2.5 py-1.5 text-xs text-[var(--text)] hover:border-[var(--accent)]"
            >
              <Sparkles className="h-3.5 w-3.5 text-[var(--secondary)]" />
              <span>{effects === "low" ? "Low effects" : "Full effects"}</span>
            </button>
            <button
              type="button"
              onClick={() => setPersistedTheme(theme === "dark" ? "light" : "dark")}
              aria-label={theme === "dark" ? "Light theme — toggle color mode" : "Obsidian theme — toggle color mode"}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface-raised)] px-2.5 py-1.5 text-xs text-[var(--text)] hover:border-[var(--accent)]"
            >
              {theme === "dark" ? (
                <>
                  <SunMedium className="h-3.5 w-3.5" />
                  <span>Light</span>
                </>
              ) : (
                <>
                  <Moon className="h-3.5 w-3.5" />
                  <span>Obsidian</span>
                </>
              )}
            </button>
          </div>
        </header>

        {unlockOpen && (
          <div className="border-b border-[var(--border)] bg-[var(--surface-raised)] px-4 sm:px-6 py-3">
            <form onSubmit={handleUnlockSubmit} className="mx-auto max-w-5xl flex flex-wrap items-center gap-3">
              <KeyRound className="h-4 w-4 text-[var(--accent)] shrink-0" />
              <label htmlFor="bootstrap-token-input" className="text-xs text-[var(--muted)]">
                Bootstrap token (<code className="font-mono">projects/.runtime/bootstrap.token</code>)
              </label>
              <input
                id="bootstrap-token-input"
                type="password"
                value={bootstrapInput}
                onChange={(e) => setBootstrapInput(e.target.value)}
                placeholder="Paste startup bootstrap token"
                className="flex-1 min-w-[180px] rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-mono text-[var(--text)] focus:outline-none focus:border-[var(--focus)]"
              />
              <button
                type="submit"
                disabled={unlockBusy}
                className="rounded-md bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-fg)] disabled:opacity-50"
              >
                {unlockBusy ? "Verifying..." : "Authenticate"}
              </button>
              {unlockError && (
                <span role="alert" className="text-xs text-[var(--danger)]">
                  {unlockError}
                </span>
              )}
            </form>
          </div>
        )}

        <main id="main-content" className="flex-1 min-w-0 p-4 sm:p-6">
          {children}
        </main>
      </div>
    </div>
  );
}
