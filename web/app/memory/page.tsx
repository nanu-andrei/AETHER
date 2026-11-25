"use client";

import React, { Suspense, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Background,
  Controls,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  AlertTriangle,
  BookMarked,
  CheckCircle2,
  GitBranch,
  History,
  Lock,
  Network,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import {
  activatePolicyCandidate,
  createMemorySnapshot,
  evaluatePolicyCandidate,
  exportMemoryVault,
  fetchMemoryGraph,
  fetchMemoryOverview,
  fetchProjects,
  proposeMemoryLesson,
  proposePolicyCandidate,
  recallProjectMemory,
  rebuildMemoryGraph,
  recordMemoryFeedback,
  rollbackPolicyVersion,
  submitRevisionPlanRequest,
  useSessionUnlocked,
} from "@/lib/api";

function edgeStroke(edgeType: string): string {
  if (edgeType === "CONTRADICTED_BY") return "#ef4444";
  if (edgeType === "FLAGS") return "#f59e0b";
  if (edgeType === "EVALUATES" || edgeType === "PROPOSES" || edgeType === "LEARNED_FROM") {
    return "#a78bfa";
  }
  return "#22d3ee";
}

function MnemosyneAtlasInner() {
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

  const [nodeTypeFilter, setNodeTypeFilter] = useState<string>("ALL");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [revisionPrompt, setRevisionPrompt] = useState<string>(
    "Strengthen scope limitations and verify metric provenance.",
  );
  const [lessonText, setLessonText] = useState<string>(
    "Separate observed calibration metrics from cross-cohort generalization inside LimitationBlock.",
  );
  const [busy, setBusy] = useState<boolean>(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const overviewQuery = useQuery({
    queryKey: ["memory-overview", activeProjectId],
    queryFn: () => fetchMemoryOverview(activeProjectId!),
    enabled: Boolean(activeProjectId && unlocked),
  });

  const graphQuery = useQuery({
    queryKey: ["memory-graph", activeProjectId],
    queryFn: () => fetchMemoryGraph(activeProjectId!, { max_hops: 3 }),
    enabled: Boolean(activeProjectId && unlocked),
  });

  const overview = overviewQuery.data;
  const graph = graphQuery.data;

  const filteredNodes = useMemo(() => {
    const raw = (graph?.nodes ?? []) as Array<{
      node_id: string;
      node_type: string;
      label: string;
      status: string;
      summary?: Record<string, unknown>;
    }>;
    if (nodeTypeFilter === "ALL") return raw;
    return raw.filter((n) => n.node_type === nodeTypeFilter);
  }, [graph?.nodes, nodeTypeFilter]);

  const rfNodes: Node[] = useMemo(() => {
    const cols = 4;
    return filteredNodes.slice(0, 60).map((n, idx) => ({
      id: n.node_id,
      position: { x: (idx % cols) * 230 + 20, y: Math.floor(idx / cols) * 105 + 20 },
      data: {
        label: `[${n.node_type}] ${n.label.slice(0, 36)} (${n.status})`,
      },
      style: {
        background: "#0f172a",
        color: "#e2e8f0",
        border:
          n.status === "rejected" || n.status === "revoked"
            ? "1px solid #ef4444"
            : n.status === "open" || n.status === "proposed"
              ? "1px solid #f59e0b"
              : "1px solid #22d3ee",
        borderRadius: "8px",
        fontSize: "11px",
        width: 205,
        padding: "6px 8px",
      },
    }));
  }, [filteredNodes]);

  const rfEdges: Edge[] = useMemo(() => {
    const allowedIds = new Set(rfNodes.map((n) => n.id));
    const raw = (graph?.edges ?? []) as Array<{
      edge_id: string;
      edge_type: string;
      from_id: string;
      to_id: string;
    }>;
    return raw
      .filter((e) => allowedIds.has(e.from_id) && allowedIds.has(e.to_id))
      .map((e) => ({
        id: e.edge_id,
        source: e.from_id,
        target: e.to_id,
        label: e.edge_type,
        style: { stroke: edgeStroke(e.edge_type), strokeWidth: 1.6 },
        labelStyle: { fill: "#94a3b8", fontSize: 9 },
      }));
  }, [graph?.edges, rfNodes]);

  const selectedNode = useMemo(
    () => filteredNodes.find((n) => n.node_id === selectedNodeId) ?? filteredNodes[0] ?? null,
    [filteredNodes, selectedNodeId],
  );

  async function refreshAll() {
    await queryClient.invalidateQueries({ queryKey: ["memory-overview", activeProjectId] });
    await queryClient.invalidateQueries({ queryKey: ["memory-graph", activeProjectId] });
  }

  async function handleRebuild() {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await rebuildMemoryGraph(activeProjectId);
      await refreshAll();
      setStatusMsg(
        `Rebuilt graph generation ${res.generation_id} (${res.node_count} nodes, ${res.edge_count} edges, backend=${res.backend_kind}).`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Graph rebuild failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRecall() {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const ctx = await recallProjectMemory(activeProjectId, { query: revisionPrompt });
      await refreshAll();
      setStatusMsg(
        `Memory recall status='${ctx.status}' (${ctx.verified_evidence_ids.length} evidence, ${ctx.relevant_issue_ids.length} issue(s), gen=${ctx.graph_generation_id}).`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Memory recall failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSnapshot() {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const snap = await createMemorySnapshot(activeProjectId, "main");
      await refreshAll();
      setStatusMsg(`Captured immutable main snapshot ${String(snap.snapshot_id).slice(0, 8)}.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Snapshot creation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handlePlanRevision() {
    if (!activeProjectId || !(overview?.snapshots?.length)) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const latestSnap = overview.snapshots[0] as { snapshot_id: string };
      const res = await submitRevisionPlanRequest(activeProjectId, {
        base_snapshot_id: latestSnap.snapshot_id,
        request_text: revisionPrompt,
        target_section_ids: ["results"],
        expected_main_head_id: latestSnap.snapshot_id,
      });
      await refreshAll();
      setStatusMsg(`Created revision plan ${String(res.plan_id).slice(0, 8)} with mandatory graph recall.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Revision planning failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleProposeLesson() {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await proposeMemoryLesson(activeProjectId, {
        task_family: "writing",
        category: "limitations",
        lesson_text: lessonText,
      });
      if (overview?.snapshots?.length) {
        const snap = overview.snapshots[0] as { snapshot_id: string };
        await recordMemoryFeedback(activeProjectId, {
          target_kind: "ManuscriptSnapshot",
          target_id: snap.snapshot_id,
          category: "scientific_correction",
          decision: "noted",
          notes: "Author feedback linked cleanly to scoped lesson proposal.",
        });
      }
      await refreshAll();
      setStatusMsg(`Proposed scoped lesson ${String(res.lesson_version_id).slice(0, 8)} (${String(res.status)}).`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Lesson proposal failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleProposeAndEvalPolicy() {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const cand = await proposePolicyCandidate(activeProjectId, {
        dense_candidates: 45,
        lexical_candidates: 35,
        final_chunks: 10,
        max_retrieval_rounds: 2,
        query_expansion: "decompose_by_method_and_limitations",
        review_checklists: [
          "distinguish_motion_from_occupancy",
          "verify_synthetic_disclosure",
          "require_limitation_block",
        ],
      });
      const ev = await evaluatePolicyCandidate(activeProjectId, String(cand.policy_version_id));
      await refreshAll();
      setStatusMsg(
        `Evaluated policy ${String(cand.policy_version_id)}: verdict='${String(ev.verdict)}', state='${String(ev.policy_state)}'.`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Policy evaluation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleActivatePolicy(policyId: string, policyHash: string) {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await activatePolicyCandidate(activeProjectId, {
        candidate_policy_id: policyId,
        expected_policy_hash: policyHash,
      });
      await refreshAll();
      setStatusMsg(`Activated policy ${String(res.active_policy_id)} with exact hash approval.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Policy activation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRollbackBaseline() {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const targetId =
        (overview?.policies?.find(
          (p) => (p as { state: string }).state === "superseded" || (p as { parent_id: string | null }).parent_id === null,
        ) as { policy_version_id: string } | undefined)?.policy_version_id ?? "pol-v1-baseline";
      const res = await rollbackPolicyVersion(activeProjectId, {
        target_policy_id: targetId,
      });
      await refreshAll();
      setStatusMsg(`Rolled back active policy to ${String(res.active_policy_id)}.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Policy rollback failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleExportVault() {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await exportMemoryVault(activeProjectId);
      setStatusMsg(
        `Exported ${res.file_count} Obsidian Markdown notes to ${res.vault_root} (preserved ${res.preserved_user_notes_dir}).`,
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Vault export failed.");
    } finally {
      setBusy(false);
    }
  }

  const nodeTypes = useMemo(() => {
    const raw = (graph?.nodes ?? []) as Array<{ node_type: string }>;
    return ["ALL", ...Array.from(new Set(raw.map((n) => n.node_type)))];
  }, [graph?.nodes]);

  return (
    <div className="mx-auto max-w-6xl space-y-6" data-testid="mnemosyne-atlas">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border)] pb-5">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-[var(--accent)]">
            UI-09 · Mnemosyne Atlas
          </p>
          <h1 className="mt-1 font-serif text-3xl tracking-tight text-[var(--text)]">
            Longitudinal Graph Memory, Revisions &amp; Policy Lab
          </h1>
          <p className="mt-2 max-w-3xl text-sm text-[var(--muted)]">
            Traverse project-isolated snapshot ancestry, claim/evidence lineage, scoped lessons, and
            evaluated policy activation/rollback backed by canonical SQLite and rebuildable graph generations.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {projects.length > 0 && (
            <select
              aria-label="Active project"
              value={activeProjectId ?? ""}
              onChange={(e) => {
                router.push(`/memory/?project=${encodeURIComponent(e.target.value)}`);
              }}
              className="max-w-full min-w-0 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs text-[var(--text)]"
            >
              {projects.map((p) => (
                <option key={p.project_id} value={p.project_id}>
                  {p.display_name} ({p.slug})
                </option>
              ))}
            </select>
          )}
        </div>
      </header>

      {!unlocked && (
        <div className="rounded-xl border border-[var(--warning)]/40 bg-[var(--warning)]/10 p-4 text-sm text-[var(--text)]">
          <div className="flex items-center gap-2 font-medium">
            <Lock className="h-4 w-4 text-[var(--warning)]" />
            Session locked — unlock with bootstrap token in the top bar to inspect Mnemosyne.
          </div>
        </div>
      )}

      {statusMsg && (
        <div className="rounded-xl border border-[var(--success)]/40 bg-[var(--success)]/10 px-4 py-3 text-xs text-[var(--text)]" role="status">
          {statusMsg}
        </div>
      )}
      {errorMsg && (
        <div className="flex items-start gap-2 rounded-xl border border-[var(--danger)]/40 bg-[var(--danger)]/10 px-4 py-3 text-xs text-[var(--danger)]" role="alert">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {unlocked && activeProjectId && overview && (
        <>
          <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 text-xs" data-testid="memory-health-bar">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2 font-mono text-[var(--text)]">
                <Network className="h-4 w-4 text-[var(--accent)]" />
                <span>{overview.status.generation_id}</span>
                <span className="rounded bg-[var(--bg)] px-2 py-0.5 text-[11px] text-[var(--accent)]">
                  backend={overview.status.backend_kind}
                </span>
                <span className="rounded bg-[var(--bg)] px-2 py-0.5 text-[11px] text-[var(--muted)]">
                  nodes={overview.status.node_count} · edges={overview.status.edge_count} · seq={overview.status.highwater_seq}
                </span>
              </div>
              {!overview.status.ladybug_native_loaded && (
                <p className="text-[11px] text-[var(--warning)]">
                  LadybugDB native extension lacks OpenSSL 3 DLL on Windows PATH; serving verified SQLite adjacency/CTE graph backend.
                </p>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={handleRecall}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 font-medium text-[var(--text)] hover:border-[var(--accent)]"
              >
                <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" />
                Run Recall
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={handleRebuild}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 font-medium text-[var(--text)] hover:border-[var(--accent)]"
              >
                <RefreshCw className="h-3.5 w-3.5 text-[var(--secondary)]" />
                Rebuild Graph
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={handleExportVault}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-3 py-1.5 font-medium text-[var(--accent)]"
              >
                <BookMarked className="h-3.5 w-3.5" />
                Export Obsidian Vault
              </button>
            </div>
          </section>

          <section className="grid gap-6 lg:grid-cols-12">
            <div className="min-w-0 space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 lg:col-span-8">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-[var(--text)]">Bounded Graph Neighborhood</h2>
                <select
                  aria-label="Filter graph nodes by type"
                  value={nodeTypeFilter}
                  onChange={(e) => setNodeTypeFilter(e.target.value)}
                  className="rounded border border-[var(--border)] bg-[var(--bg)] px-2.5 py-1 text-xs text-[var(--text)]"
                >
                  {nodeTypes.map((nt) => (
                    <option key={nt} value={nt}>
                      {nt}
                    </option>
                  ))}
                </select>
              </div>
              <div className="h-[320px] w-full rounded-lg border border-[var(--border)] bg-[#070b14]" data-testid="memory-reactflow">
                <ReactFlow
                  nodes={rfNodes}
                  edges={rfEdges}
                  fitView
                  onNodeClick={(_evt, node) => setSelectedNodeId(node.id)}
                >
                  <Background color="#1e293b" gap={20} />
                  <Controls />
                </ReactFlow>
              </div>
            </div>

            <div className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 lg:col-span-4" data-testid="graph-node-inspector">
              <h2 className="text-sm font-semibold text-[var(--text)]">Accessible Node &amp; Path Inspector</h2>
              {selectedNode ? (
                <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs">
                  <div className="font-mono text-[var(--accent)]">{selectedNode.node_type}</div>
                  <div className="font-medium text-[var(--text)]">{selectedNode.label}</div>
                  <div className="font-mono text-[11px] text-[var(--muted)]">
                    id: {selectedNode.node_id} · status: {selectedNode.status}
                  </div>
                </div>
              ) : (
                <p className="text-xs text-[var(--muted)]">No nodes projected yet.</p>
              )}
              <div tabIndex={0} role="region" aria-label="Graph nodes list" className="max-h-52 space-y-1.5 overflow-auto">
                {filteredNodes.slice(0, 25).map((n) => (
                  <button
                    key={n.node_id}
                    type="button"
                    onClick={() => setSelectedNodeId(n.node_id)}
                    className={`w-full rounded border px-2.5 py-1.5 text-left text-[11px] ${
                      selectedNode?.node_id === n.node_id
                        ? "border-[var(--accent)] bg-[var(--accent)]/10 text-[var(--text)]"
                        : "border-[var(--border)] bg-[var(--bg)] text-[var(--muted)]"
                    }`}
                  >
                    <span className="font-mono text-[var(--accent)]">[{n.node_type}]</span> {n.label.slice(0, 44)}
                  </button>
                ))}
              </div>
            </div>
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <div className="space-y-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5" data-testid="snapshots-revisions-panel">
              <div className="flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
                  <GitBranch className="h-4 w-4 text-[var(--accent)]" />
                  Snapshot Ancestry &amp; Revision Planning ({(overview.snapshots ?? []).length})
                </h2>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleSnapshot}
                  className="rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-fg)] hover:opacity-90 disabled:opacity-50"
                >
                  Capture Snapshot
                </button>
              </div>
              <div className="space-y-2">
                <label className="text-xs text-[var(--text)]" htmlFor="revision-plan-input">
                  Targeted Revision Request (Recalls Memory Before Planning)
                </label>
                <div className="flex gap-2">
                  <input
                    id="revision-plan-input"
                    value={revisionPrompt}
                    onChange={(e) => setRevisionPrompt(e.target.value)}
                    className="flex-1 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-xs text-[var(--text)]"
                  />
                  <button
                    type="button"
                    disabled={busy || (overview.snapshots ?? []).length === 0}
                    onClick={handlePlanRevision}
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)] disabled:opacity-40"
                  >
                    Plan Revision
                  </button>
                </div>
              </div>
              <div tabIndex={0} role="region" aria-label="Snapshot ancestry list" className="max-h-40 space-y-1.5 overflow-auto text-xs">
                {(overview.snapshots ?? []).map((s) => {
                  const snap = s as { snapshot_id: string; snapshot_hash: string; branch_id: string };
                  return (
                    <div key={snap.snapshot_id} className="flex items-center justify-between rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 font-mono text-[11px]">
                      <span>{snap.snapshot_id.slice(0, 8)} ({snap.branch_id})</span>
                      <span className="text-[var(--muted)]">{snap.snapshot_hash.slice(0, 12)}</span>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="space-y-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5" data-testid="lessons-policy-panel">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
                  <History className="h-4 w-4 text-[var(--secondary)]" />
                  Lessons &amp; Evaluated Policy Lab
                </h2>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleProposeAndEvalPolicy}
                    className="rounded-lg bg-[var(--secondary)] px-3 py-1.5 text-xs font-medium text-[var(--bg)] hover:opacity-90"
                  >
                    Evaluate Policy Candidate
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleRollbackBaseline}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-2.5 py-1.5 text-xs text-[var(--text)]"
                  >
                    <RotateCcw className="h-3 w-3" />
                    Rollback Baseline
                  </button>
                </div>
              </div>

              <div className="flex gap-2">
                <input
                  aria-label="Scoped lesson proposal"
                  value={lessonText}
                  onChange={(e) => setLessonText(e.target.value)}
                  className="flex-1 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-xs text-[var(--text)]"
                />
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleProposeLesson}
                  className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)]"
                >
                  Propose Lesson
                </button>
              </div>

              <div tabIndex={0} role="region" aria-label="Policy proposals list" className="max-h-48 space-y-2 overflow-auto text-xs" data-testid="policies-list">
                {(overview.policies ?? []).map((p) => {
                  const pol = p as {
                    policy_version_id: string;
                    policy_hash: string;
                    state: string;
                  };
                  return (
                    <div
                      key={pol.policy_version_id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded border border-[var(--border)] bg-[var(--bg)] p-2.5"
                    >
                      <div>
                        <span className="font-mono font-semibold text-[var(--text)]">
                          {pol.policy_version_id}
                        </span>{" "}
                        <span className="rounded bg-[var(--surface)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--accent)]">
                          {pol.state}
                        </span>
                      </div>
                      {pol.state === "eligible" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleActivatePolicy(pol.policy_version_id, pol.policy_hash)}
                          className="inline-flex items-center gap-1 rounded bg-[var(--success)] px-2.5 py-1 text-[11px] font-medium text-[var(--bg)]"
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          Approve &amp; Activate
                        </button>
                      )}
                      {pol.state === "rejected" && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-[var(--danger)]">
                          <ShieldAlert className="h-3 w-3" />
                          Blocked by holdout gate
                        </span>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  );
}

export default function MemoryPage() {
  return (
    <Suspense fallback={<div className="p-6 text-sm text-[var(--muted)]">Loading Mnemosyne Atlas...</div>}>
      <MnemosyneAtlasInner />
    </Suspense>
  );
}
