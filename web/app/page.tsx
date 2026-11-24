import Link from "next/link";

export default function LaunchpadPage() {
  return (
    <section
      data-testid="project-launchpad"
      className="mx-auto max-w-5xl space-y-8"
    >
      <div className="rounded-xl border border-[var(--border)] bg-gradient-to-br from-[var(--surface)] via-[var(--surface)] to-[var(--surface-raised)] p-8 shadow-[var(--shadow)]">
        <p className="font-mono text-xs uppercase tracking-[0.2em] text-[var(--accent)]">
          AETHER · Observatory of Knowledge
        </p>
        <h1 className="mt-3 text-4xl font-semibold tracking-tight text-[var(--text)]">
          Source-grounded scientific research workbench
        </h1>
        <p className="mt-3 max-w-2xl text-base text-[var(--muted)]">
          Deterministic 20-stage orchestration, isolated project evidence stores,
          and human-gated publication workflows running locally on Windows.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <button
            type="button"
            className="rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[#06121a] transition-opacity hover:opacity-90"
          >
            New project
          </button>
          <Link
            href="/settings/"
            className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-4 py-2 text-sm font-medium text-[var(--text)] hover:border-[var(--accent)]"
          >
            Inspect local capabilities
          </Link>
        </div>
      </div>

      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <h2 className="text-sm font-semibold text-[var(--text)]">
          Recent local projects
        </h2>
        <p className="mt-2 text-sm text-[var(--muted)]">
          No local research projects are loaded yet. Authenticate your loopback
          session or create a project via CLI (<code className="font-mono">aether init</code>)
          to inspect persisted runs.
        </p>
      </div>
    </section>
  );
}
