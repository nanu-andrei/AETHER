"use client";

import React, { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileArchive,
  Lock,
  Play,
  ShieldCheck,
} from "lucide-react";
import {
  ApiProblemError,
  decideFinalManuscriptApproval,
  decideReviewIssue,
  exportManuscriptBundle,
  fetchProjects,
  fetchReviewOverview,
  fetchStyleOverview,
  runManuscriptReview,
  runOriginalityScreen,
  runPublicationStyleReview,
  useSessionUnlocked,
  type ExportBundleResponse,
} from "@/lib/api";

function ReviewTribunalInner() {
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

  const reviewQuery = useQuery({
    queryKey: ["review-overview", activeProjectId],
    queryFn: () => fetchReviewOverview(activeProjectId!),
    enabled: Boolean(activeProjectId && unlocked),
  });

  const [manuscriptTitle, setManuscriptTitle] = useState<string>("AETHER Empirical Research Study");
  const [approvalHashOverride, setApprovalHashOverride] = useState<string | null>(null);
  const [lastExport, setLastExport] = useState<ExportBundleResponse | null>(null);
  const [busy, setBusy] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const review = reviewQuery.data;
  const effectiveApprovalHash = approvalHashOverride ?? review?.manuscript_hash ?? "";

  async function handleRunReview() {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const res = await runManuscriptReview(activeProjectId);
      setApprovalHashOverride(null);
      await queryClient.invalidateQueries({ queryKey: ["review-overview", activeProjectId] });
      setStatusMessage(
        `6-perspective review complete: ${res.issues.length} issue(s) inspected (${res.open_blocking_count} blocking).`,
      );
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Review execution failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDecideIssue(issueId: string, status: "resolved" | "wont_fix") {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMessage(null);
    try {
      await decideReviewIssue(activeProjectId, issueId, {
        status,
        resolution_note: status === "resolved" ? "Verified in Review Tribunal." : "Accepted scope limitation.",
      });
      await queryClient.invalidateQueries({ queryKey: ["review-overview", activeProjectId] });
      setStatusMessage(`Marked review issue ${issueId.slice(0, 8)} as ${status}.`);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Issue update failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleFinalApproval(decision: "approved" | "rejected") {
    if (!activeProjectId || !effectiveApprovalHash) return;
    setBusy(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const rec = await decideFinalManuscriptApproval(activeProjectId, {
        decision,
        expected_manuscript_hash: effectiveApprovalHash,
        note: `Review Tribunal ${decision} decision`,
      });
      await queryClient.invalidateQueries({ queryKey: ["review-overview", activeProjectId] });
      setStatusMessage(
        `FINAL_MANUSCRIPT approval set to '${rec.status}' for hash ${rec.target_hash.slice(0, 12)}.`,
      );
    } catch (err) {
      if (err instanceof ApiProblemError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage(err instanceof Error ? err.message : "Approval failed.");
      }
    } finally {
      setBusy(false);
    }
  }

  async function handleExport(mode: "draft" | "verified") {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const bundle = await exportManuscriptBundle(activeProjectId, {
        title: manuscriptTitle.trim() || "AETHER Research Manuscript",
        mode,
        compile_pdf: true,
      });
      setLastExport(bundle);
      setStatusMessage(
        `Generated ${bundle.mode} export bundle (${bundle.file_count} files, compiler: ${bundle.compiler_status}).`,
      );
    } catch (err) {
      if (err instanceof ApiProblemError) {
        setErrorMessage(`Export blocked (${err.code}): ${err.message}`);
      } else {
        setErrorMessage(err instanceof Error ? err.message : "Export failed.");
      }
    } finally {
      setBusy(false);
    }
  }

  const isApprovedCurrent =
    review?.final_approval?.status === "approved" &&
    review?.final_approval?.target_hash === review?.manuscript_hash;

  return (
    <div className="mx-auto max-w-6xl space-y-6" data-testid="review-tribunal">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border)] pb-5">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-[var(--accent)]">
            UI-07 · Review Tribunal &amp; Verified Export
          </p>
          <h1 className="mt-1 font-serif text-3xl tracking-tight text-[var(--text)]">
            Six-Perspective Scientific Audit &amp; Exact-Hash Export Gates
          </h1>
          <p className="mt-2 max-w-3xl text-sm text-[var(--muted)]">
            Execute deterministic six-perspective peer review, resolve open critical/major findings, bind human
            approval to the exact manuscript revision hash, and emit sanitized LaTeX/Markdown/BibTeX bundles.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {projects.length > 0 && (
            <select
              aria-label="Active project"
              value={activeProjectId ?? ""}
              onChange={(e) => {
                router.push(`/review/?project=${encodeURIComponent(e.target.value)}`);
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
          {activeProjectId && (
            <Link
              href={`/manuscript/?project=${encodeURIComponent(activeProjectId)}`}
              className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-3 py-2 text-xs text-[var(--text)] hover:border-[var(--accent)]"
            >
              Back to Manuscript Studio
            </Link>
          )}
        </div>
      </header>

      {!unlocked && (
        <div className="rounded-xl border border-[var(--warning)]/40 bg-[var(--warning)]/10 p-4 text-sm text-[var(--text)]">
          <div className="flex items-center gap-2 font-medium">
            <Lock className="h-4 w-4 text-[var(--warning)]" />
            Session locked — unlock with bootstrap token in the top bar to review or export.
          </div>
        </div>
      )}

      {statusMessage && (
        <div
          className="rounded-xl border border-[var(--success)]/40 bg-[var(--success)]/10 px-4 py-3 text-xs text-[var(--text)]"
          role="status"
        >
          {statusMessage}
        </div>
      )}
      {errorMessage && (
        <div
          className="flex items-start gap-2 rounded-xl border border-[var(--danger)]/40 bg-[var(--danger)]/10 px-4 py-3 text-xs text-[var(--danger)]"
          role="alert"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{errorMessage}</span>
        </div>
      )}

      {unlocked && activeProjectId && review && (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="min-w-0 space-y-4 lg:col-span-7">
            <section className="space-y-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
                    <ShieldCheck className="h-4 w-4 text-[var(--accent)]" />
                    6-Perspective Tribunal
                  </h2>
                  <p className="mt-1 break-all font-mono text-[11px] text-[var(--muted)]">
                    Current manuscript hash: {review.manuscript_hash}
                  </p>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleRunReview}
                  className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-[var(--accent-fg)] hover:opacity-90 disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  Run 6-Perspective Review
                </button>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {review.perspectives_evaluated.map((p) => (
                  <span
                    key={p}
                    className="rounded-full border border-[var(--border)] bg-[var(--bg)] px-2.5 py-0.5 font-mono text-[10px] text-[var(--muted)]"
                  >
                    {p}
                  </span>
                ))}
              </div>

              <div className="space-y-2.5" data-testid="review-issues-list">
                {review.issues.length === 0 ? (
                  <div className="rounded-lg border border-[var(--success)]/30 bg-[var(--success)]/5 p-3 text-xs text-[var(--text)]">
                    No active review issues recorded for the current manuscript state.
                  </div>
                ) : (
                  review.issues.map((issue) => {
                    const details = issue.details as {
                      perspective?: string;
                      message?: string;
                      remediation?: string;
                    };
                    return (
                      <div
                        key={issue.issue_id}
                        className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-[var(--text)]">
                            [{issue.severity.toUpperCase()}] {issue.category}
                          </span>
                          <span
                            className={`rounded-full px-2 py-0.5 font-mono text-[10px] ${
                              issue.status === "open"
                                ? "bg-[var(--danger)]/15 text-[var(--danger)]"
                                : "bg-[var(--success)]/15 text-[var(--success)]"
                            }`}
                          >
                            {issue.status}
                          </span>
                        </div>
                        <p className="text-[var(--text)]">{details.message ?? "Finding recorded."}</p>
                        {details.remediation && (
                          <p className="text-[11px] text-[var(--muted)]">
                            Remediation: {details.remediation}
                          </p>
                        )}
                        {issue.status === "open" && (
                          <div className="flex flex-wrap gap-2 pt-1">
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleDecideIssue(issue.issue_id, "resolved")}
                              className="rounded border border-[var(--success)]/40 bg-[var(--success)]/10 px-2.5 py-1 text-[11px] text-[var(--success)] hover:bg-[var(--success)]/20"
                            >
                              Mark Resolved
                            </button>
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleDecideIssue(issue.issue_id, "wont_fix")}
                              className="rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-[11px] text-[var(--muted)]"
                            >
                              Waive (Scope Caveat)
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            </section>
          </div>

          <div className="space-y-4 lg:col-span-5">
            <section className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5" data-testid="final-approval-panel">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
                <CheckCircle2 className="h-4 w-4 text-[var(--success)]" />
                Exact-Hash Human Approval Gate
              </h2>
              <p className="text-xs text-[var(--muted)]">
                Verified exports remain cryptographically locked to the exact SHA-256 hash of all section revisions.
                Any subsequent edit invalidates approval.
              </p>
              <div className="space-y-1">
                <label className="text-[11px] font-mono text-[var(--muted)]" htmlFor="expected-hash-input">
                  expected_manuscript_hash
                </label>
                <input
                  id="expected-hash-input"
                  value={effectiveApprovalHash}
                  onChange={(e) => setApprovalHashOverride(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--text)]"
                />
              </div>
              <div className="text-xs">
                Current Approval Status:{" "}
                <span className="font-mono font-semibold text-[var(--accent)]">
                  {review.final_approval
                    ? `${review.final_approval.status} (${review.final_approval.target_hash.slice(0, 10)})`
                    : "none"}
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy || review.open_blocking_count > 0}
                  onClick={() => handleFinalApproval("approved")}
                  className="rounded-lg bg-[var(--success)] px-3.5 py-2 text-xs font-medium text-[var(--bg)] hover:opacity-90 disabled:opacity-40"
                >
                  Approve Exact Manuscript
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleFinalApproval("rejected")}
                  className="rounded-lg border border-[var(--danger)]/40 bg-[var(--danger)]/10 px-3 py-2 text-xs font-medium text-[var(--danger)]"
                >
                  Reject
                </button>
              </div>
            </section>

            <section className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5" data-testid="export-bundle-panel">
              <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
                <FileArchive className="h-4 w-4 text-[var(--secondary)]" />
                Sanitized Deliverable Export
              </h2>
              <div className="space-y-1">
                <label className="text-xs text-[var(--text)]" htmlFor="export-title-input">
                  Manuscript Export Title
                </label>
                <input
                  id="export-title-input"
                  value={manuscriptTitle}
                  onChange={(e) => setManuscriptTitle(e.target.value)}
                  className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-xs text-[var(--text)]"
                />
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleExport("draft")}
                  className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-2 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)]"
                >
                  Export Draft Bundle
                </button>
                <button
                  type="button"
                  disabled={busy || !isApprovedCurrent}
                  onClick={() => handleExport("verified")}
                  className="rounded-lg bg-[var(--accent)] px-3.5 py-2 text-xs font-medium text-[var(--accent-fg)] hover:opacity-90 disabled:opacity-40"
                >
                  Export Verified Bundle
                </button>
              </div>

              {lastExport && (
                <div className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs" data-testid="export-bundle-result">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-semibold text-[var(--text)]">
                      {lastExport.mode.toUpperCase()} · {lastExport.file_count} files
                    </span>
                    <span className="font-mono text-[11px] text-[var(--warning)]">
                      compiler: {lastExport.compiler_status}
                    </span>
                  </div>
                  <p className="text-[11px] text-[var(--muted)]">{lastExport.compiler_detail}</p>
                  <div className="font-mono text-[10px] text-[var(--muted)]">
                    {lastExport.files.join(", ")}
                  </div>
                  <a
                    href={`/api/v1/projects/${encodeURIComponent(activeProjectId)}/export/bundle/${encodeURIComponent(lastExport.bundle_artifact_id)}`}
                    className="inline-flex items-center gap-1.5 rounded border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-2.5 py-1 text-[11px] font-medium text-[var(--accent)]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download Sanitized ZIP
                  </a>
                </div>
              )}
            </section>

            <StyleAndOriginalityPanel
              projectId={activeProjectId}
              onStatus={setStatusMessage}
              onError={setErrorMessage}
            />
          </div>
        </div>
      )}
    </div>
  );
}

function StyleAndOriginalityPanel({
  projectId,
  onStatus,
  onError,
}: {
  projectId: string;
  onStatus: (msg: string | null) => void;
  onError: (msg: string | null) => void;
}) {
  const queryClient = useQueryClient();
  const [busy, setBusy] = useState<boolean>(false);
  const styleQuery = useQuery({
    queryKey: ["style-overview", projectId],
    queryFn: () => fetchStyleOverview(projectId),
  });
  const latestOrig = styleQuery.data?.latest_originality as
    | { status?: string; checked_corpus_hash?: string }
    | null
    | undefined;
  const latestStyleRev = styleQuery.data?.latest_style_review as
    | { rubric_total_score?: number; hard_failure?: number | boolean }
    | null
    | undefined;

  async function handleOriginality() {
    setBusy(true);
    onError(null);
    try {
      const res = await runOriginalityScreen(projectId);
      await queryClient.invalidateQueries({ queryKey: ["style-overview", projectId] });
      onStatus(`Originality screen status='${String(res.status)}' (${(res.matches as unknown[]).length} matches).`);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Originality screen failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleStyleReview() {
    setBusy(true);
    onError(null);
    try {
      const res = await runPublicationStyleReview(projectId);
      await queryClient.invalidateQueries({ queryKey: ["style-overview", projectId] });
      onStatus(
        `Publication rubric: ${String(res.rubric_total_score)}/100 (hard_failure=${String(res.hard_failure)}, originality=${String(res.originality_status)}).`,
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : "Style review failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5"
      data-testid="style-originality-panel"
    >
      <h2 className="text-sm font-semibold text-[var(--text)]">
        Scriptorium · Originality &amp; Publication Rubric
      </h2>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={handleOriginality}
          className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)]"
        >
          Run Originality Check
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={handleStyleReview}
          className="rounded-lg border border-[var(--accent)]/40 bg-[var(--accent)]/15 px-3 py-1.5 text-xs font-medium text-[var(--accent)]"
        >
          Run Style Review
        </button>
      </div>
      <div className="space-y-1 font-mono text-[11px] text-[var(--muted)]">
        <div>Originality: {latestOrig ? String(latestOrig.status) : "not_run"}</div>
        <div>
          Rubric Score:{" "}
          {latestStyleRev
            ? `${String(latestStyleRev.rubric_total_score)}/100 (hard_failure=${Boolean(latestStyleRev.hard_failure)})`
            : "not_run"}
        </div>
      </div>
    </section>
  );
}

export default function ReviewPage() {
  return (
    <Suspense
      fallback={<div className="p-6 text-sm text-[var(--muted)]">Loading Review Tribunal...</div>}
    >
      <ReviewTribunalInner />
    </Suspense>
  );
}
