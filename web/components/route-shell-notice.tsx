"use client";

import React from "react";
import Link from "next/link";

export function RouteShellNotice({
  testId,
  eyebrow,
  title,
  description,
  milestoneNote,
}: {
  testId: string;
  eyebrow: string;
  title: string;
  description: string;
  milestoneNote: string;
}) {
  return (
    <section data-testid={testId} className="mx-auto max-w-5xl space-y-6">
      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <p className="font-mono text-xs uppercase tracking-[0.18em] text-[var(--accent)]">
          {eyebrow}
        </p>
        <h1 className="mt-2 text-2xl font-semibold text-[var(--text)]">{title}</h1>
        <p className="mt-2 text-sm text-[var(--muted)]">{description}</p>
        <div className="mt-4 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-4 font-mono text-xs text-[var(--muted)]">
          {milestoneNote}
        </div>
        <div className="mt-5 flex gap-3">
          <Link
            href="/"
            className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)]"
          >
            Return to Launchpad
          </Link>
          <Link
            href="/settings/"
            className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)]"
          >
            System Control
          </Link>
        </div>
      </div>
    </section>
  );
}
