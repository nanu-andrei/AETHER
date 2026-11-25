"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { fetchCapabilities, fetchHealth, useSessionUnlocked } from "@/lib/api";

export default function SettingsPage() {
  const unlocked = useSessionUnlocked();

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });

  const capsQuery = useQuery({
    queryKey: ["capabilities"],
    queryFn: fetchCapabilities,
    enabled: unlocked,
  });

  const health = healthQuery.data;
  const caps = capsQuery.data;

  return (
    <section data-testid="capabilities-panel" className="mx-auto max-w-5xl space-y-6">
      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <p className="font-mono text-xs uppercase tracking-[0.18em] text-[var(--accent)]">
          UI-08 · System Control
        </p>
        <h1 className="mt-2 text-2xl font-semibold text-[var(--text)]">
          Local Readiness &amp; Provider Diagnostics
        </h1>
        <p className="mt-2 text-sm text-[var(--muted)]">
          Runtime credentials remain server-side in <code className="font-mono">.env</code> and
          are never sent to the browser. Run <code className="font-mono">aether doctor</code> or
          unlock your loopback session for full capability diagnostics.
        </p>

        {health ? (
          <dl className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-3 font-mono text-xs">
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-4">
              <dt className="text-[var(--muted)]">Instance ID</dt>
              <dd className="mt-1 text-[var(--text)] break-all">{health.instance_id}</dd>
            </div>
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-4">
              <dt className="text-[var(--muted)]">Database &amp; Worker</dt>
              <dd className="mt-1 text-[var(--text)]">
                DB: {health.db_status} · Worker: {health.worker_status}
              </dd>
            </div>
            <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-4">
              <dt className="text-[var(--muted)]">API &amp; Static UI</dt>
              <dd className="mt-1 text-[var(--text)]">
                {health.api_contract_version} (v{health.release_version}) · Static:{" "}
                {health.static_ui_ready ? "ready" : "not_built"}
              </dd>
            </div>
          </dl>
        ) : (
          <div className="mt-6 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-4 text-sm text-[var(--warning)]">
            {healthQuery.isError
              ? "Local API unreachable. Start with `aether serve` to inspect live diagnostics."
              : "Checking local health endpoint..."}
          </div>
        )}
      </div>

      {unlocked && caps && (
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-[var(--text)]">
              Authenticated Capability &amp; Provider Matrix
            </h2>
            <span className="font-mono text-xs text-[var(--accent)]">
              Provider: {caps.provider_config_state} · Gemini key: {caps.gemini_key_present ? "configured" : "absent"}
            </span>
          </div>
          <p className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-3 text-xs text-[var(--muted)]">
            {caps.terms_notice}
          </p>
          <div tabIndex={0} role="region" aria-label="Local capabilities matrix" className="overflow-x-auto">
            <table className="w-full text-left font-mono text-xs">
              <thead>
                <tr className="border-b border-[var(--border)] text-[var(--muted)]">
                  <th className="py-2 pr-4">Capability</th>
                  <th className="py-2 pr-4">State</th>
                  <th className="py-2 pr-4">Version</th>
                  <th className="py-2">Detail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border)]/60">
                {caps.capabilities.map((cap) => (
                  <tr key={cap.name}>
                    <td className="py-2 pr-4 text-[var(--text)]">{cap.name}</td>
                    <td
                      className={`py-2 pr-4 ${
                        cap.state === "ready"
                          ? "text-[var(--success)]"
                          : cap.state === "not_installed"
                            ? "text-[var(--warning)]"
                            : "text-[var(--danger)]"
                      }`}
                    >
                      {cap.state}
                    </td>
                    <td className="py-2 pr-4 text-[var(--muted)]">{cap.version ?? "-"}</td>
                    <td className="py-2 text-[var(--muted)]">{cap.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
