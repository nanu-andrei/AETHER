"use client";

import React, { Suspense, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  FlaskConical,
  Lock,
  Play,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import {
  ApiProblemError,
  decideContribution,
  fetchContributions,
  fetchProjectExperiments,
  fetchProjects,
  fetchResearchInventory,
  fetchStagedClaims,
  proposeContribution,
  runExperimentRecipe,
  setupSampleProject,
  stageProjectClaim,
  useSessionUnlocked,
} from "@/lib/api";

const ReactECharts = dynamic(() => import("echarts-for-react"), {
  ssr: false,
  loading: () => (
    <div className="h-[220px] flex items-center justify-center rounded-lg border border-[var(--border)] bg-[var(--bg)] font-mono text-xs text-[var(--muted)]">
      Loading chart...
    </div>
  ),
});

function ExperimentLabInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const unlocked = useSessionUnlocked();

  const urlProjectId = searchParams.get("project");
  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
    enabled: unlocked,
  });

  const projects = projectsQuery.data?.items ?? [];
  const activeProjectId = urlProjectId || projects[0]?.project_id || null;

  const [recipeId, setRecipeId] = useState<
    "binary_detection_v1" | "descriptive_stats_v1" | "outlier_iqr_v1" | "compare_groups_v1"
  >("descriptive_stats_v1");
  const [csvPath, setCsvPath] = useState<string>("original_work/synthetic_occupancy_sessions.csv");
  const [claimText, setClaimText] = useState<string>("");
  const [contribStatement, setContribStatement] = useState<string>("");
  const [contribLimitation, setContribLimitation] = useState<string>(
    "Evaluated only on the registered project session cohort; requires external cross-building validation.",
  );
  const [busy, setBusy] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const inventoryQuery = useQuery({
    queryKey: ["inventory", activeProjectId],
    queryFn: () => fetchResearchInventory(activeProjectId!),
    enabled: Boolean(activeProjectId && unlocked),
  });

  const resultsQuery = useQuery({
    queryKey: ["experiments", activeProjectId],
    queryFn: () => fetchProjectExperiments(activeProjectId!),
    enabled: Boolean(activeProjectId && unlocked),
  });

  const claimsQuery = useQuery({
    queryKey: ["staged-claims", activeProjectId],
    queryFn: () => fetchStagedClaims(activeProjectId!),
    enabled: Boolean(activeProjectId && unlocked),
  });

  const contribsQuery = useQuery({
    queryKey: ["contributions", activeProjectId],
    queryFn: () => fetchContributions(activeProjectId!),
    enabled: Boolean(activeProjectId && unlocked),
  });

  const inv = inventoryQuery.data;
  const results = useMemo(() => resultsQuery.data?.items ?? [], [resultsQuery.data]);
  const claims = claimsQuery.data?.items ?? [];
  const contribs = contribsQuery.data?.items ?? [];

  const effectiveCsvPath = inv?.datasets[0]?.relative_path ?? csvPath;

  const chartOption = useMemo(() => {
    const numericRows = results.filter((r) => typeof r.value === "number").slice(0, 10);
    return {
      backgroundColor: "transparent",
      tooltip: { trigger: "axis" },
      grid: { left: 48, right: 20, top: 24, bottom: 48 },
      xAxis: {
        type: "category",
        data: numericRows.map((r) => `${r.metric}\n(${r.units})`),
        axisLabel: { color: "#94a3b8", fontSize: 10 },
      },
      yAxis: {
        type: "value",
        axisLabel: { color: "#94a3b8", fontSize: 10 },
        splitLine: { lineStyle: { color: "#1e293b" } },
      },
      series: [
        {
          type: "bar",
          data: numericRows.map((r) => Number(r.value)),
          itemStyle: { color: "#38bdf8", borderRadius: [4, 4, 0, 0] },
        },
      ],
    };
  }, [results]);

  async function refreshAll() {
    if (!activeProjectId) return;
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["inventory", activeProjectId] }),
      queryClient.invalidateQueries({ queryKey: ["experiments", activeProjectId] }),
      queryClient.invalidateQueries({ queryKey: ["staged-claims", activeProjectId] }),
      queryClient.invalidateQueries({ queryKey: ["contributions", activeProjectId] }),
    ]);
  }

  async function handleSetupSample() {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMessage(null);
    try {
      const s = await setupSampleProject(activeProjectId);
      setCsvPath(s.csv_relative_path);
      setStatusMessage(`Prepared synthetic sample dataset: ${s.csv_relative_path}`);
      await refreshAll();
    } catch (err: unknown) {
      setErrorMessage(err instanceof ApiProblemError ? err.message : "Sample setup failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRunRecipe(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const defaultParams: Record<string, unknown> =
        recipeId === "binary_detection_v1"
          ? { threshold: 0.5, label_col: "occupancy_label", score_col: "csi_variance_score" }
          : recipeId === "compare_groups_v1"
            ? { group_col: "occupancy_label", value_col: "csi_variance_score", units: "ratio" }
            : { value_col: "csi_variance_score", units: "ratio" };

      const res = await runExperimentRecipe(activeProjectId, {
        recipe_id: recipeId,
        relative_csv_path: effectiveCsvPath,
        params: defaultParams,
      });
      setStatusMessage(
        `Executed ${res.recipe_id} (${res.result_ids.length} deterministic metrics stored, dataset sha256=${res.dataset_manifest_hash.slice(0, 10)}...).`,
      );
      await refreshAll();
    } catch (err: unknown) {
      setErrorMessage(err instanceof ApiProblemError ? err.message : "Experiment execution failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleStageClaim(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProjectId || !claimText.trim()) return;
    setBusy(true);
    setErrorMessage(null);
    try {
      const latestResultIds = results[0] ? [results[0].result_id] : [];
      const res = await stageProjectClaim(activeProjectId, {
        text: claimText.trim(),
        kind: "original",
        result_ids: latestResultIds,
      });
      setClaimText("");
      setStatusMessage(`Claim staged (${res.verification_state}): ${res.rationale ?? ""}`);
      await refreshAll();
    } catch (err: unknown) {
      setErrorMessage(err instanceof ApiProblemError ? err.message : "Could not stage claim.");
    } finally {
      setBusy(false);
    }
  }

  async function handleProposeContribution(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProjectId || !contribStatement.trim()) return;
    setBusy(true);
    setErrorMessage(null);
    try {
      const res = await proposeContribution(activeProjectId, {
        statement: contribStatement.trim(),
        kind: "evaluation",
        result_ids: results.slice(0, 2).map((r) => r.result_id),
        limitations: [contribLimitation.trim()],
      });
      setContribStatement("");
      setStatusMessage(`Contribution proposed (hash=${res.target_hash.slice(0, 12)}...). Human approval required.`);
      await refreshAll();
    } catch (err: unknown) {
      setErrorMessage(err instanceof ApiProblemError ? err.message : "Contribution proposal rejected.");
    } finally {
      setBusy(false);
    }
  }

  async function handleContributionDecision(
    contributionId: string,
    targetHash: string,
    decision: "approved" | "rejected",
  ) {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMessage(null);
    try {
      const res = await decideContribution(activeProjectId, contributionId, {
        decision,
        expected_target_hash: targetHash,
        note: `Reviewed in Experiment Lab (${decision}).`,
      });
      setStatusMessage(`Contribution ${res.status} (hash=${res.target_hash.slice(0, 12)}...).`);
      await refreshAll();
    } catch (err: unknown) {
      setErrorMessage(err instanceof ApiProblemError ? err.message : "Decision failed.");
    } finally {
      setBusy(false);
    }
  }

  if (!unlocked) {
    return (
      <section data-testid="experiment-laboratory" className="mx-auto max-w-4xl rounded-xl border border-[var(--border)] bg-[var(--surface)] p-8">
        <div className="flex items-center gap-3 text-[var(--warning)]">
          <Lock className="h-5 w-5" />
          <h1 className="text-xl font-semibold text-[var(--text)]">Unlock local session to enter Experiment Laboratory</h1>
        </div>
        <p className="mt-2 text-sm text-[var(--muted)]">
          Use <strong>Unlock session</strong> in the header to inspect data dictionaries, run whitelisted statistical recipes, and verify claims.
        </p>
      </section>
    );
  }

  return (
    <section data-testid="experiment-laboratory" className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.18em] text-[var(--accent)]">
            UI-05 · Experiment Laboratory
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-[var(--text)]">
            Original Research, Deterministic Recipes &amp; Scientific Gates
          </h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Read-only AST code &amp; CSV data dictionaries, reviewed zero-eval statistical recipes, claim grounding, and exact-hash contribution approvals.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="exp-project-select" className="font-mono text-xs text-[var(--muted)]">
            Project
          </label>
          <select
            id="exp-project-select"
            value={activeProjectId ?? ""}
            onChange={(e) => router.push(`/experiments/?project=${encodeURIComponent(e.target.value)}`)}
            className="max-w-full min-w-0 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-sm text-[var(--text)]"
          >
            {projects.length === 0 ? <option value="">No projects yet</option> : null}
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                {p.display_name} ({p.slug})
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={!activeProjectId || busy}
            onClick={handleSetupSample}
            className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)]"
          >
            Seed synthetic sample CSV
          </button>
        </div>
      </header>

      {statusMessage ? (
        <div data-testid="exp-status-banner" className="rounded-lg border border-[var(--success)]/40 bg-[var(--success)]/10 px-4 py-2.5 text-sm text-[var(--success)]">
          {statusMessage}
        </div>
      ) : null}
      {errorMessage ? (
        <div data-testid="exp-error-banner" role="alert" className="rounded-lg border border-[var(--danger)]/50 bg-[var(--danger)]/10 px-4 py-2.5 text-sm text-[var(--danger)]">
          {errorMessage}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1fr_1.1fr]">
        <div className="min-w-0 space-y-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-wider text-[var(--accent)]">
            <Database className="h-4 w-4" />
            <span>Read-Only Original Work Inventory</span>
          </div>

          {inv?.sensitivity_flags.length ? (
            <div className="rounded-lg border border-[var(--warning)]/50 bg-[var(--warning)]/10 p-3 text-xs text-[var(--warning)]">
              {inv.sensitivity_flags.map((flag) => (
                <p key={flag}>{flag}</p>
              ))}
            </div>
          ) : null}

          <div data-testid="dataset-inventory" className="space-y-2">
            {(inv?.datasets ?? []).length === 0 ? (
              <p className="text-xs text-[var(--muted)]">No datasets in original_work/ yet. Click &ldquo;Seed synthetic sample CSV&rdquo; to evaluate locally.</p>
            ) : (
              inv!.datasets.map((ds) => (
                <div key={ds.relative_path} className="rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 font-mono">
                    <span className="break-all text-[var(--text)]">{ds.relative_path}</span>
                    <span className="text-[var(--accent)]">{ds.row_count} rows · sha {ds.sha256.slice(0, 10)}...</span>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {ds.columns.map((c) => (
                      <span key={c.name} className="rounded border border-[var(--border)] px-2 py-0.5 font-mono text-[10px] text-[var(--muted)]">
                        {c.name} ({c.dtype})
                      </span>
                    ))}
                  </div>
                </div>
              ))
            )}
          </div>

          <form onSubmit={handleRunRecipe} className="space-y-3 border-t border-[var(--border)] pt-4">
            <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-wider text-[var(--accent)]">
              <FlaskConical className="h-4 w-4" />
              <span>Run Reviewed Deterministic Recipe</span>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="recipe-select" className="block font-mono text-[11px] text-[var(--muted)]">
                  Whitelisted recipe
                </label>
                <select
                  id="recipe-select"
                  value={recipeId}
                  onChange={(e) => setRecipeId(e.target.value as typeof recipeId)}
                  className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-sm text-[var(--text)]"
                >
                  <option value="descriptive_stats_v1">descriptive_stats_v1 (Mean, Median, 95% CI)</option>
                  <option value="binary_detection_v1">binary_detection_v1 (Precision, Recall, F1)</option>
                  <option value="outlier_iqr_v1">outlier_iqr_v1 (Tukey IQR + MAD)</option>
                  <option value="compare_groups_v1">compare_groups_v1 (Welch t + Cohen d)</option>
                </select>
              </div>
              <div>
                <label htmlFor="csv-path-input" className="block font-mono text-[11px] text-[var(--muted)]">
                  Dataset path
                </label>
                <input
                  id="csv-path-input"
                  value={effectiveCsvPath}
                  onChange={(e) => setCsvPath(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 font-mono text-xs text-[var(--text)]"
                />
              </div>
            </div>
            <button
              type="submit"
              disabled={!activeProjectId || busy}
              className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[var(--accent-fg)] disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              <span>Execute deterministic recipe</span>
            </button>
          </form>
        </div>

        <div className="min-w-0 space-y-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <div className="flex items-center justify-between">
            <span className="font-mono text-xs uppercase tracking-wider text-[var(--accent)]">
              Registered Metrics &amp; Uncertainty ({results.length})
            </span>
          </div>

          {results.length > 0 ? (
            <>
              <div data-testid="metrics-echarts">
                <ReactECharts option={chartOption} style={{ height: 210, width: "100%" }} />
              </div>
              <div data-testid="experiment-results-list" tabIndex={0} role="region" aria-label="Experiment results list" className="max-h-[210px] overflow-auto space-y-2">
                {results.slice(0, 12).map((r) => (
                  <div key={r.result_id} className="rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-xs">
                    <div className="flex items-center justify-between font-mono">
                      <span className="font-semibold text-[var(--text)]">{r.metric}: {String(r.value)} {r.units}</span>
                      <span className="text-[var(--muted)]">{r.recipe_id}</span>
                    </div>
                    {r.limitations[0] ? (
                      <p className="mt-1 text-[11px] text-[var(--muted)]">{r.limitations[0]}</p>
                    ) : null}
                  </div>
                ))}
              </div>
            </>
          ) : (
            <p className="py-10 text-center text-xs text-[var(--muted)]">No deterministic results computed yet.</p>
          )}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="min-w-0 space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-wider text-[var(--accent)]">
            <Sparkles className="h-4 w-4" />
            <span>Staged Claims &amp; Contradiction Verification ({claims.length})</span>
          </div>
          <form onSubmit={handleStageClaim} className="flex flex-wrap gap-2">
            <input
              id="stage-claim-input"
              value={claimText}
              onChange={(e) => setClaimText(e.target.value)}
              placeholder="Stage an original claim citing latest deterministic result..."
              className="min-w-[160px] flex-1 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-sm text-[var(--text)]"
            />
            <button
              type="submit"
              disabled={!activeProjectId || busy || !claimText.trim()}
              className="rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-fg)] disabled:opacity-50"
            >
              Verify &amp; Stage Claim
            </button>
          </form>
          <div data-testid="staged-claims-list" className="space-y-2">
            {claims.map((c) => (
              <div key={c.claim_id} className="rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs">
                <div className="flex items-center justify-between font-mono">
                  <span className="text-[var(--accent)]">{c.claim_type}</span>
                  <span
                    className={`rounded px-2 py-0.5 ${
                      c.verification_state === "verified"
                        ? "bg-[var(--success)]/15 text-[var(--success)]"
                        : "bg-[var(--warning)]/15 text-[var(--warning)]"
                    }`}
                  >
                    {c.verification_state}
                  </span>
                </div>
                <p className="mt-1 text-[var(--text)]">{c.text}</p>
                {c.rationale ? <p className="mt-1 text-[11px] text-[var(--muted)]">{c.rationale}</p> : null}
              </div>
            ))}
          </div>
        </div>

        <div className="min-w-0 space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-wider text-[var(--accent)]">
            <ShieldAlert className="h-4 w-4" />
            <span>Novelty &amp; Contribution Approval Gate ({contribs.length})</span>
          </div>
          <form onSubmit={handleProposeContribution} className="space-y-2">
            <input
              id="contrib-statement-input"
              value={contribStatement}
              onChange={(e) => setContribStatement(e.target.value)}
              placeholder="Cautious contribution statement grounded in registered metrics..."
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-sm text-[var(--text)]"
            />
            <div className="flex flex-wrap gap-2">
              <input
                aria-label="Contribution limitation"
                value={contribLimitation}
                onChange={(e) => setContribLimitation(e.target.value)}
                className="min-w-[160px] flex-1 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-xs text-[var(--muted)]"
              />
              <button
                type="submit"
                disabled={!activeProjectId || busy || !contribStatement.trim()}
                className="rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-fg)] disabled:opacity-50"
              >
                Propose Contribution
              </button>
            </div>
          </form>

          <div data-testid="contributions-list" className="space-y-2">
            {contribs.map((ct) => (
              <div key={ct.contribution_id} className="rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs space-y-2">
                <div className="flex items-center justify-between font-mono">
                  <span className="text-[var(--muted)]">hash {ct.target_hash.slice(0, 12)}...</span>
                  <span className="text-[var(--accent)]">{ct.status}</span>
                </div>
                <p className="text-[var(--text)]">{ct.statement}</p>
                {ct.status === "proposed" ? (
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleContributionDecision(ct.contribution_id, ct.target_hash, "approved")}
                      className="inline-flex items-center gap-1 rounded bg-[var(--success)] px-2.5 py-1 text-[11px] font-medium text-[#051b11]"
                    >
                      <CheckCircle2 className="h-3 w-3" /> Approve exact contribution
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => handleContributionDecision(ct.contribution_id, ct.target_hash, "rejected")}
                      className="inline-flex items-center gap-1 rounded border border-[var(--danger)] px-2.5 py-1 text-[11px] font-medium text-[var(--danger)]"
                    >
                      <AlertTriangle className="h-3 w-3" /> Reject
                    </button>
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

export default function ExperimentsPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl rounded-xl border border-[var(--border)] bg-[var(--surface)] p-8 font-mono text-sm text-[var(--muted)]">
          Loading Experiment Laboratory...
        </div>
      }
    >
      <ExperimentLabInner />
    </Suspense>
  );
}
