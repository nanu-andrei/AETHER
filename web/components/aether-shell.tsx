"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BookOpen,
  Compass,
  FlaskConical,
  FileText,
  GitBranch,
  Scale,
  Settings,
  Sparkles,
  SunMedium,
  Moon,
} from "lucide-react";

type HealthSummary = {
  status: string;
  worker_status: string;
  release_version: string;
};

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

export function AetherShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [health, setHealth] = useState<HealthSummary | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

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
        className="w-[232px] shrink-0 border-r border-[var(--border)] bg-[var(--surface)] flex flex-col justify-between p-4"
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
            <span>{health?.worker_status ?? "offline"}</span>
          </div>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-[var(--border)] bg-[var(--surface)]/80 px-6 flex items-center justify-between">
          <div className="font-mono text-xs uppercase tracking-[0.14em] text-[var(--muted)]">
            Local Research Workbench · M0 Shell
          </div>
          <button
            type="button"
            onClick={() => setTheme((prev) => (prev === "dark" ? "light" : "dark"))}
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
        </header>

        <main id="main-content" className="flex-1 p-6">
          {children}
        </main>
      </div>
    </div>
  );
}
