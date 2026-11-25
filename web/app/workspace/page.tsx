"use client";

import React, { Suspense, useMemo, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { Edge } from "@xyflow/react";
import { CheckCircle2, Pause, Play, RotateCcw, ShieldAlert, Square, Sparkles } from "lucide-react";
import {
  ApiProblemError,
  cancelProjectRun,
  fetchProject,
  fetchProjectEvidence,
  fetchProjectExperiments,
  fetchProjectRuns,
  fetchProjectSections,
  fetchRunDetail,
  pauseProjectRun,
  resumeProjectRun,
  setupSampleProject,
  startProjectRun,
  submitApprovalDecision,
  useSessionUnlocked,
} from "@/lib/api";
import { useRunEvents } from "@/lib/use-run-events";
import type { WorkflowStageNode } from "@/components/workflow-canvas";

const WorkflowCanvas = dynamic(
  () => import("@/components/workflow-canvas").then((m) => m.WorkflowCanvas),
  {
    ssr: false,
    loading: () => (
      <div className="h-[360px] flex items-center justify-center rounded-xl border border-[var(--border)] bg-[var(--bg)] font-mono text-xs text-[var(--muted)]">
        Loading workflow graph...
      </div>
    ),
  },
);

const M1_STAGE_TOPOLOGY = [
  { id: "STG-01", title: "Workspace Init", subtitle: "Config & policy manifest" },
  { id: "STG-02", title: "Original Ingestion", subtitle: "Register CSV dataset" },
  { id: "STG-07", title: "Source Acquisition", subtitle: "Content-addressed PDF" },
  { id: "STG-08", title: "Document Parsing", subtitle: "PyMuPDF / Docling spans" },
  { id: "STG-09", title: "Hybrid Indexing", subtitle: "FTS5 + local Qdrant" },
  { id: "STG-12", title: "Experiment Analysis", subtitle: "Binary detection metrics" },
  { id: "STG-10", title: "Evidence Extraction", subtitle: "RRF + exact span check" },
  { id: "STG-15", title: "Section Authoring", subtitle: "AST citations & results" },
] as const;

const FULL_20_STAGE_TOPOLOGY = [
  { id: "STG-01", title: "Workspace Init", subtitle: "Config & policy manifest" },
  { id: "STG-02", title: "Original Ingestion", subtitle: "Register CSV & dataset" },
  { id: "STG-03", title: "Research Intake", subtitle: "Plan & Gemini synthesis" },
  { id: "STG-04", title: "Gap & Query Plan", subtitle: "Literature query design" },
  { id: "STG-05", title: "Paper Discovery", subtitle: "Academic search & screen" },
  { id: "STG-06", title: "Rights & Ranking", subtitle: "Venue & OA checks" },
  { id: "STG-07", title: "Source Acquisition", subtitle: "Content-addressed PDFs" },
  { id: "STG-08", title: "Document Parsing", subtitle: "PyMuPDF / Docling spans" },
  { id: "STG-09", title: "Hybrid Indexing", subtitle: "FTS5 + local Qdrant" },
  { id: "STG-10", title: "Evidence Extraction", subtitle: "RRF + exact span check" },
  { id: "STG-11", title: "Experiment Design", subtitle: "Deterministic recipe plan" },
  { id: "STG-12", title: "Experiment Analysis", subtitle: "Python compute + figures" },
  { id: "STG-13", title: "Citation & BibTeX", subtitle: "Verified bibliography" },
  { id: "STG-14", title: "Outline & Claims", subtitle: "6-section claim links" },
  { id: "STG-15", title: "Section Authoring", subtitle: "Multi-section AST prose" },
  { id: "STG-16", title: "Peer & Style Review", subtitle: "6-perspective + Scriptorium" },
  { id: "STG-17", title: "Revision & Integrity", subtitle: "Originality & checks" },
  { id: "STG-18", title: "Mnemosyne Memory", subtitle: "Graph snapshot & reconcile" },
  { id: "STG-19", title: "Approval Gate", subtitle: "FINAL_MANUSCRIPT hash" },
  { id: "STG-20", title: "Final Export", subtitle: "TeX/Zip & Obsidian vault" },
] as const;

function MissionControlInner() {
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();

  const projectId = params.get("project");
  const runIdParam = params.get("run");

  const unlocked = useSessionUnlocked();
  const [selectedStageId, setSelectedStageId] = useState<string>("STG-01");
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState<boolean>(false);
  const [discoverOnline, setDiscoverOnline] = useState<boolean>(false);
  const [approvalNote, setApprovalNote] = useState<string>("Verified evidence spans and deterministic experiment metrics.");

  const projectQuery = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => fetchProject(projectId!),
    enabled: Boolean(projectId && unlocked),
  });

  const runsQuery = useQuery({
    queryKey: ["runs", projectId],
    queryFn: () => fetchProjectRuns(projectId!),
    enabled: Boolean(projectId && unlocked),
  });

  const activeRunId = useMemo(() => {
    if (runIdParam) return runIdParam;
    const latest = runsQuery.data?.items?.[0];
    return latest?.run_id ?? projectQuery.data?.latest_run?.run_id ?? null;
  }, [runIdParam, runsQuery.data, projectQuery.data]);

  const runDetailQuery = useQuery({
    queryKey: ["run", projectId, activeRunId],
    queryFn: () => fetchRunDetail(projectId!, activeRunId!),
    enabled: Boolean(projectId && activeRunId && unlocked),
    refetchInterval: (query) => {
      const status = query.state.data?.run.status;
      return status === "queued" || status === "running" ? 1500 : false;
    },
  });

  const evidenceQuery = useQuery({
    queryKey: ["evidence", projectId],
    queryFn: () => fetchProjectEvidence(projectId!),
    enabled: Boolean(projectId && unlocked),
  });

  const experimentsQuery = useQuery({
    queryKey: ["experiments", projectId],
    queryFn: () => fetchProjectExperiments(projectId!),
    enabled: Boolean(projectId && unlocked),
  });

  const sectionsQuery = useQuery({
    queryKey: ["sections", projectId],
    queryFn: () => fetchProjectSections(projectId!),
    enabled: Boolean(projectId && unlocked),
  });

  const { events: liveEvents, connectionState } = useRunEvents(
    projectId,
    activeRunId,
    0,
    Boolean(projectId && activeRunId && unlocked),
  );

  const runDetail = runDetailQuery.data ?? null;

  const mergedEvents = useMemo(() => {
    const persisted = runDetail?.recent_events ?? [];
    const bySeq = new Map<number, (typeof persisted)[number]>();
    for (const evt of persisted) bySeq.set(evt.seq, evt);
    for (const evt of liveEvents) bySeq.set(evt.seq, evt);
    return Array.from(bySeq.values()).sort((a, b) => a.seq - b.seq).slice(-40);
  }, [runDetail, liveEvents]);

  const { nodes, edges, latestAttemptByStage, activeTopology } = useMemo(() => {
    const attempts = runDetail?.stage_attempts ?? [];
    const byStage = new Map<string, typeof attempts>();
    for (const att of attempts) {
      const list = byStage.get(att.stage_id) ?? [];
      list.push(att);
      byStage.set(att.stage_id, list);
    }

    const isFullPipeline =
      runDetail?.run.workflow_version === "aether-full-20stage-1.0" ||
      attempts.some((att) => !M1_STAGE_TOPOLOGY.some((m) => m.id === att.stage_id));
    const topology = isFullPipeline ? FULL_20_STAGE_TOPOLOGY : M1_STAGE_TOPOLOGY;

    const builtNodes: WorkflowStageNode[] = topology.map((stg, idx) => {
      const stageAtts = byStage.get(stg.id) ?? [];
      const latest = stageAtts[stageAtts.length - 1];
      return {
        id: stg.id,
        type: "stage",
        position: { x: (idx % 4) * 245, y: Math.floor(idx / 4) * 145 },
        data: {
          stageId: stg.id,
          title: stg.title,
          subtitle: stg.subtitle,
          status: latest?.ui_status ?? "pending",
          attempts: stageAtts.length,
          selected: selectedStageId === stg.id,
        },
      };
    });

    const builtEdges: Edge[] = topology.slice(0, -1).map((stg, idx) => {
      const nextStg = topology[idx + 1];
      const active = runDetail?.run.active_stage === nextStg.id && runDetail?.run.status === "running";
      return {
        id: `${stg.id}->${nextStg.id}`,
        source: stg.id,
        target: nextStg.id,
        animated: active,
      };
    });

    return { nodes: builtNodes, edges: builtEdges, latestAttemptByStage: byStage, activeTopology: topology };
  }, [runDetail, selectedStageId]);

  async function runAction(fn: () => Promise<void>) {
    setActionBusy(true);
    setActionError(null);
    try {
      await fn();
      await queryClient.invalidateQueries({ queryKey: ["run", projectId, activeRunId] });
      await queryClient.invalidateQueries({ queryKey: ["runs", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["evidence", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["experiments", projectId] });
      await queryClient.invalidateQueries({ queryKey: ["sections", projectId] });
    } catch (err: unknown) {
      setActionError(err instanceof ApiProblemError ? err.message : "Operation failed.");
    } finally {
      setActionBusy(false);
    }
  }

  if (!projectId) {
    return (
      <section data-testid="mission-control" className="mx-auto max-w-5xl">
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
          <p className="font-mono text-xs uppercase tracking-[0.18em] text-[var(--accent)]">
            UI-02 · Mission Control
          </p>
          <h1 className="mt-2 text-2xl font-semibold text-[var(--text)]">20-Stage LangGraph Workflow</h1>
          <p className="mt-2 text-sm text-[var(--muted)]">
            No project selected. Create or open a project from Launchpad to inspect stage attempts, checkpoints, and SSE telemetry.
          </p>
          <Link
            href="/"
            className="mt-4 inline-block rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)]"
          >
            Return to Launchpad
          </Link>
        </div>
      </section>
    );
  }

  const run = runDetailQuery.data?.run ?? null;
  const pendingApproval =
    runDetailQuery.data?.approvals.find((a) => a.status === "pending" && a.kind === "final_manuscript") ??
    runDetailQuery.data?.approvals.find((a) => a.status === "pending") ??
    null;
  const selectedAttempts = latestAttemptByStage.get(selectedStageId) ?? [];
  const latestSelectedAttempt = selectedAttempts[selectedAttempts.length - 1] ?? null;
  const evidenceItems = evidenceQuery.data?.items ?? [];
  const experimentItems = experimentsQuery.data?.items ?? [];
  const sectionItems = sectionsQuery.data?.items ?? [];

  return (
    <section data-testid="mission-control" className="mx-auto max-w-7xl space-y-6">
      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.18em] text-[var(--accent)]">
            UI-02 · Mission Control {run ? `· ${run.status.replaceAll("_", " ")}` : ""}
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-[var(--text)]">
            {projectQuery.data?.display_name ?? "Workspace"}
          </h1>
          <p className="mt-1 font-mono text-xs text-[var(--muted)]">
            Project: {projectId} {activeRunId ? `· Run: ${activeRunId}` : "· No runs queued"} · SSE: {connectionState}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={!unlocked || actionBusy}
            onClick={() =>
              runAction(async () => {
                await setupSampleProject(projectId);
              })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)] disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" />
            <span>Prepare Sample Fixture</span>
          </button>

          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-2.5 py-1.5 text-xs text-[var(--text)]">
            <input
              type="checkbox"
              checked={discoverOnline}
              onChange={(e) => setDiscoverOnline(e.target.checked)}
              className="h-3.5 w-3.5 accent-[var(--accent)]"
            />
            <span>Online discovery (STG-05)</span>
          </label>

          <button
            type="button"
            disabled={!unlocked || actionBusy}
            onClick={() =>
              runAction(async () => {
                const created = await startProjectRun(projectId, {
                  pipeline_mode: "full",
                  discover_online: discoverOnline,
                });
                router.replace(
                  `/workspace/?project=${encodeURIComponent(projectId)}&run=${encodeURIComponent(created.run_id)}`,
                );
              })
            }
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3.5 py-1.5 text-xs font-semibold text-[var(--accent-fg)] disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            <span>Start full 20-stage paper</span>
          </button>

          <button
            type="button"
            disabled={!unlocked || actionBusy}
            onClick={() =>
              runAction(async () => {
                const created = await startProjectRun(projectId, {
                  pipeline_mode: "vertical_slice",
                });
                router.replace(
                  `/workspace/?project=${encodeURIComponent(projectId)}&run=${encodeURIComponent(created.run_id)}`,
                );
              })
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)] disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            <span>Start vertical slice</span>
          </button>

          {run && (run.status === "queued" || run.status === "running") && (
            <button
              type="button"
              disabled={!unlocked || actionBusy}
              onClick={() =>
                runAction(async () => {
                  await pauseProjectRun(projectId, run.run_id);
                })
              }
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs text-[var(--text)] disabled:opacity-50"
            >
              <Pause className="h-3.5 w-3.5" />
              <span>Pause</span>
            </button>
          )}

          {run && (run.status === "paused" || run.status === "waiting_quota" || run.status === "failed") && (
            <button
              type="button"
              disabled={!unlocked || actionBusy}
              onClick={() =>
                runAction(async () => {
                  await resumeProjectRun(projectId, run.run_id);
                })
              }
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--warning)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs text-[var(--warning)] disabled:opacity-50"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>Resume</span>
            </button>
          )}

          {run && run.status !== "completed_verified" && run.status !== "cancelled" && (
            <button
              type="button"
              disabled={!unlocked || actionBusy}
              onClick={() =>
                runAction(async () => {
                  await cancelProjectRun(projectId, run.run_id);
                })
              }
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--danger)]/60 bg-[var(--surface-raised)] px-3 py-1.5 text-xs text-[var(--danger)] disabled:opacity-50"
            >
              <Square className="h-3.5 w-3.5" />
              <span>Cancel</span>
            </button>
          )}
        </div>
      </div>

      {actionError && (
        <div role="alert" className="rounded-lg border border-[var(--danger)] bg-[var(--surface)] px-4 py-3 text-sm text-[var(--danger)]">
          {actionError}
        </div>
      )}

      {pendingApproval && run && (
        <div
          data-testid="pending-approval-gate"
          className="rounded-xl border border-[var(--warning)] bg-[var(--surface)] p-5 space-y-3"
        >
          <div className="flex items-center gap-2 text-sm font-semibold text-[var(--warning)]">
            <ShieldAlert className="h-4 w-4" />
            <span>Human Approval Required · {pendingApproval.kind.replaceAll("_", " ")}</span>
          </div>
          <p className="font-mono text-xs text-[var(--muted)] break-all">
            Target content hash: <strong className="text-[var(--text)]">{pendingApproval.target_hash}</strong>
          </p>
          <div className="flex flex-wrap items-center gap-3">
            <input
              type="text"
              aria-label="Approval rationale"
              value={approvalNote}
              onChange={(e) => setApprovalNote(e.target.value)}
              className="flex-1 min-w-[240px] rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs text-[var(--text)]"
            />
            <button
              type="button"
              disabled={actionBusy}
              onClick={() =>
                runAction(async () => {
                  await submitApprovalDecision(projectId, run.run_id, {
                    approval_id: pendingApproval.approval_id,
                    decision: "approved",
                    expected_target_hash: pendingApproval.target_hash,
                    note: approvalNote,
                  });
                })
              }
              className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--success)] px-3.5 py-1.5 text-xs font-semibold text-[#06121a] disabled:opacity-50"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              <span>Approve exact revision</span>
            </button>
            <button
              type="button"
              disabled={actionBusy}
              onClick={() =>
                runAction(async () => {
                  await submitApprovalDecision(projectId, run.run_id, {
                    approval_id: pendingApproval.approval_id,
                    decision: "rejected",
                    expected_target_hash: pendingApproval.target_hash,
                    note: approvalNote,
                  });
                })
              }
              className="rounded-lg border border-[var(--danger)] px-3 py-1.5 text-xs text-[var(--danger)] disabled:opacity-50"
            >
              Reject
            </button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 space-y-4">
          <WorkflowCanvas nodes={nodes} edges={edges} onSelectStage={setSelectedStageId} />

          <div className="flex flex-wrap gap-2" aria-label="Accessible stage selector">
            {activeTopology.map((stg) => {
              const atts = latestAttemptByStage.get(stg.id) ?? [];
              const latest = atts[atts.length - 1];
              return (
                <button
                  key={stg.id}
                  type="button"
                  onClick={() => setSelectedStageId(stg.id)}
                  className={`rounded-md border px-2.5 py-1 font-mono text-xs ${
                    selectedStageId === stg.id
                      ? "border-[var(--accent)] bg-[var(--surface-raised)] text-[var(--text)]"
                      : "border-[var(--border)] bg-[var(--surface)] text-[var(--muted)]"
                  }`}
                >
                  {stg.id}: {latest?.ui_status ?? "pending"}
                </button>
              );
            })}
          </div>
        </div>

        <aside className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <p className="font-mono text-xs uppercase tracking-[0.16em] text-[var(--accent)]">
            Stage Inspector · {selectedStageId}
          </p>
          {latestSelectedAttempt ? (
            <dl className="space-y-2 font-mono text-xs">
              <div>
                <dt className="text-[var(--muted)]">Status / Attempts</dt>
                <dd className="text-[var(--text)]">
                  {latestSelectedAttempt.ui_status} ({selectedAttempts.length} attempt(s))
                </dd>
              </div>
              <div>
                <dt className="text-[var(--muted)]">Input Fingerprint</dt>
                <dd className="text-[var(--text)] break-all">{latestSelectedAttempt.input_fingerprint}</dd>
              </div>
              {latestSelectedAttempt.output_manifest_id && (
                <div>
                  <dt className="text-[var(--muted)]">Output Manifest ID</dt>
                  <dd className="text-[var(--text)] break-all">{latestSelectedAttempt.output_manifest_id}</dd>
                </div>
              )}
              {latestSelectedAttempt.error && (
                <div>
                  <dt className="text-[var(--danger)]">Last Error</dt>
                  <dd className="text-[var(--danger)] break-words">
                    {JSON.stringify(latestSelectedAttempt.error)}
                  </dd>
                </div>
              )}
            </dl>
          ) : (
            <p className="text-xs text-[var(--muted)]">Stage has not executed in the selected run yet.</p>
          )}
        </aside>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[var(--text)]">
            Verified Evidence Spans ({evidenceItems.length})
          </h2>
          {evidenceItems.length === 0 ? (
            <p className="text-xs text-[var(--muted)]">No evidence extracted yet.</p>
          ) : (
            <ul className="space-y-2.5">
              {evidenceItems.map((ev) => (
                <li key={ev.evidence_id} className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-3 text-xs space-y-1">
                  <div className="flex items-center justify-between font-mono text-[11px]">
                    <span className={ev.relation === "contradicts" ? "text-[var(--warning)]" : "text-[var(--success)]"}>
                      {ev.relation}
                    </span>
                    <span className="text-[var(--muted)]">
                      p.{Number(ev.locator.page_index ?? 0) + 1} · [{ev.start_offset}:{ev.end_offset})
                    </span>
                  </div>
                  <p className="text-[var(--text)]">&ldquo;{ev.exact_text}&rdquo;</p>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[var(--text)]">
            Deterministic Experiment Metrics ({experimentItems.length})
          </h2>
          {experimentItems.length === 0 ? (
            <p className="text-xs text-[var(--muted)]">No experiment metrics computed yet.</p>
          ) : (
            <dl className="space-y-2 font-mono text-xs">
              {experimentItems.map((item) => (
                <div
                  key={item.result_id}
                  className="flex items-center justify-between rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-2"
                >
                  <dt className="text-[var(--muted)]">{item.metric}</dt>
                  <dd className="text-[var(--text)] font-semibold">
                    {String(item.value)} <span className="text-[10px] font-normal text-[var(--muted)]">{item.units}</span>
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </div>

        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[var(--text)]">
            Evidence-Linked Section ({sectionItems.length})
          </h2>
          {sectionItems.length === 0 ? (
            <p className="text-xs text-[var(--muted)]">No manuscript section drafted yet.</p>
          ) : (
            <div className="space-y-3">
              {sectionItems.map((sec) => (
                <article
                  key={sec.section_id}
                  className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-3 text-xs space-y-2"
                >
                  <div className="flex items-center justify-between font-mono text-[11px] text-[var(--muted)]">
                    <span>{sec.kind}</span>
                    <span>{sec.claim_count} claims</span>
                  </div>
                  <pre className="whitespace-pre-wrap font-sans text-xs leading-relaxed text-[var(--text)]">
                    {sec.markdown}
                  </pre>
                </article>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
        <h2 className="text-sm font-semibold text-[var(--text)]">Durable Run Event Log (SSE)</h2>
        {mergedEvents.length === 0 ? (
          <p className="mt-2 font-mono text-xs text-[var(--muted)]">No events recorded for this run.</p>
        ) : (
          <ul tabIndex={0} aria-label="Durable run event log" className="mt-3 max-h-56 overflow-y-auto space-y-1 font-mono text-xs">
            {mergedEvents.map((evt) => (
              <li key={evt.seq} className="flex items-center justify-between gap-4 border-b border-[var(--border)]/50 py-1">
                <span className="text-[var(--accent)]">
                  #{evt.seq} {evt.type} {evt.stage_id ? `(${evt.stage_id})` : ""}
                </span>
                <span className="text-[var(--muted)] truncate">{JSON.stringify(evt.payload)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

export default function WorkspacePage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-5xl rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6 font-mono text-xs text-[var(--muted)]">
          Loading Mission Control workspace...
        </div>
      }
    >
      <MissionControlInner />
    </Suspense>
  );
}
