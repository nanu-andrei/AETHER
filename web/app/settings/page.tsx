"use client";

import React, { useEffect, useState } from "react";

type HealthData = {
  status: string;
  instance_id: string;
  release_version: string;
  api_contract_version: string;
  db_status: string;
  worker_status: string;
  static_ui_ready: boolean;
};

export default function SettingsPage() {
  const [health, setHealth] = useState<HealthData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/v1/health", { signal: controller.signal })
      .then(async (res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return (await res.json()) as HealthData;
      })
      .then((data) => {
        setHealth(data);
        setError(null);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError("Local API unreachable. Start with `aether serve` to inspect live diagnostics.");
      });
    return () => controller.abort();
  }, []);

  return (
    <section
      data-testid="capabilities-panel"
      className="mx-auto max-w-5xl space-y-6"
    >
      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <p className="font-mono text-xs uppercase tracking-[0.18em] text-[var(--accent)]">
          UI-08 · System Control
        </p>
        <h1 className="mt-2 text-2xl font-semibold text-[var(--text)]">
          Local Readiness & Provider Diagnostics
        </h1>
        <p className="mt-2 text-sm text-[var(--muted)]">
          Runtime credentials remain server-side in <code className="font-mono">.env</code> and
          are never sent to the browser. Run <code className="font-mono">aether doctor</code> or
          authenticate a loopback session for detailed capability probes.
        </p>

        {health ? (
          <dl className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-3 font-mono text-xs">
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-4">
              <dt className="text-[var(--muted)]">Instance ID</dt>
              <dd className="mt-1 text-[var(--text)] break-all">{health.instance_id}</dd>
            </div>
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-4">
              <dt className="text-[var(--muted)]">Database & Worker</dt>
              <dd className="mt-1 text-[var(--text)]">
                DB: {health.db_status} · Worker: {health.worker_status}
              </dd>
            </div>
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-4">
              <dt className="text-[var(--muted)]">API & Static UI</dt>
              <dd className="mt-1 text-[var(--text)]">
                {health.api_contract_version} (v{health.release_version}) · Static:{" "}
                {health.static_ui_ready ? "ready" : "not_built"}
              </dd>
            </div>
          </dl>
        ) : (
          <div className="mt-6 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-4 text-sm text-[var(--warning)]">
            {error ?? "Checking local health endpoint..."}
          </div>
        )}
      </div>
    </section>
  );
}
