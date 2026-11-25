"use client";

import React, { Suspense, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Download,
  FileUp,
  HelpCircle,
  Lock,
  Pin,
  Search,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import {
  ApiProblemError,
  acquireProjectPaper,
  discoverProjectPapers,
  fetchProjectPapers,
  fetchProjects,
  fetchStyleOverview,
  registerProjectPaper,
  updateProjectPaper,
  uploadPaperPdf,
  useSessionUnlocked,
  verifyStyleExemplar,
  type PaperRecordSummary,
} from "@/lib/api";
import { PdfPreviewCanvas } from "@/components/pdf-preview-canvas";

const RETRACTION_BADGE: Record<string, { label: string; tone: string }> = {
  retracted: {
    label: "Retracted",
    tone: "border-[var(--danger)]/60 bg-[var(--danger)]/15 text-[var(--danger)]",
  },
  expression_of_concern: {
    label: "Expression of Concern",
    tone: "border-[var(--warning)]/60 bg-[var(--warning)]/15 text-[var(--warning)]",
  },
  corrected: {
    label: "Corrected / Erratum",
    tone: "border-[var(--accent)]/60 bg-[var(--accent)]/15 text-[var(--accent)]",
  },
  verified_clean: {
    label: "Retraction Check: Clean",
    tone: "border-[var(--success)]/60 bg-[var(--success)]/15 text-[var(--success)]",
  },
  unknown: {
    label: "Retraction: Unknown",
    tone: "border-[var(--border)] bg-[var(--surface-raised)] text-[var(--muted)]",
  },
};

function LiteratureVaultInner() {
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

  const [statusFilter, setStatusFilter] = useState<string>("");
  const [selectedOnly, setSelectedOnly] = useState<boolean>(false);
  const [searchTerm, setSearchTerm] = useState<string>("");
  const [discoveryQuery, setDiscoveryQuery] = useState<string>("");
  const [selectedDoiOrTitle, setSelectedDoiOrTitle] = useState<string>("");
  const [manualOpen, setManualOpen] = useState<boolean>(false);
  const [manualTitle, setManualTitle] = useState<string>("");
  const [manualDoi, setManualDoi] = useState<string>("");
  const [manualYear, setManualYear] = useState<string>("2024");
  const [selectedPaperId, setSelectedPaperId] = useState<string | null>(null);
  const [overrideReason, setOverrideReason] = useState<string>("");
  const [actionBusy, setActionBusy] = useState<boolean>(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const papersQuery = useQuery({
    queryKey: ["papers", activeProjectId, statusFilter, selectedOnly, searchTerm],
    queryFn: () =>
      fetchProjectPapers(activeProjectId!, {
        status: statusFilter || undefined,
        user_selected: selectedOnly ? true : undefined,
        search: searchTerm || undefined,
        limit: 100,
      }),
    enabled: Boolean(activeProjectId && unlocked),
  });

  const papers = useMemo(() => papersQuery.data?.items ?? [], [papersQuery.data]);

  const activePaper: PaperRecordSummary | null = useMemo(() => {
    if (!papers.length) return null;
    if (selectedPaperId) {
      const match = papers.find((p) => p.paper_id === selectedPaperId);
      if (match) return match;
    }
    return papers[0] ?? null;
  }, [papers, selectedPaperId]);

  async function refreshPapers() {
    if (!activeProjectId) return;
    await queryClient.invalidateQueries({ queryKey: ["papers", activeProjectId] });
  }

  async function handleDiscover(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProjectId) return;
    setActionBusy(true);
    setActionError(null);
    setActionMessage(null);
    try {
      const trimmedSelected = selectedDoiOrTitle.trim();
      const selectedInputs = trimmedSelected
        ? trimmedSelected.toLowerCase().startsWith("10.") || trimmedSelected.toLowerCase().includes("doi.org/")
          ? [{ doi: trimmedSelected }]
          : trimmedSelected.toLowerCase().startsWith("https://") || trimmedSelected.toLowerCase().startsWith("http://")
            ? [{ url: trimmedSelected }]
            : [{ title: trimmedSelected }]
        : undefined;

      const res = await discoverProjectPapers(activeProjectId, {
        queries: discoveryQuery.trim() ? [discoveryQuery.trim()] : [],
        selected_papers: selectedInputs,
      });
      setActionMessage(
        `Discovery updated ${res.discovered_count} works (exact selected=${res.resolved_selected_count}, ambiguous=${res.ambiguous_selected_count}).`,
      );
      if (res.items[0]) {
        setSelectedPaperId(res.items[0].paper_id);
      }
      await refreshPapers();
    } catch (err: unknown) {
      setActionError(err instanceof ApiProblemError ? err.message : "Discovery failed.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handlePaperUpdate(
    paperId: string,
    payload: Parameters<typeof updateProjectPaper>[2],
    successNotice: string,
  ) {
    if (!activeProjectId) return;
    setActionBusy(true);
    setActionError(null);
    setActionMessage(null);
    try {
      const updated = await updateProjectPaper(activeProjectId, paperId, payload);
      setSelectedPaperId(updated.paper_id);
      setActionMessage(successNotice);
      await refreshPapers();
    } catch (err: unknown) {
      setActionError(err instanceof ApiProblemError ? err.message : "Update rejected.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleAcquire(paperId: string) {
    if (!activeProjectId) return;
    setActionBusy(true);
    setActionError(null);
    setActionMessage(null);
    try {
      const res = await acquireProjectPaper(activeProjectId, paperId, {});
      setActionMessage(
        res.status === "acquired"
          ? `Acquired verified PDF (${res.source?.sha256.slice(0, 10) ?? ""}...).`
          : `Acquisition blocked/paywalled (${res.detail}). Upload a local PDF or record waiver if needed.`,
      );
      await refreshPapers();
    } catch (err: unknown) {
      setActionError(err instanceof ApiProblemError ? err.message : "Acquisition request failed.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleLocalPdfUpload(paperId: string, fileList: FileList | null) {
    const file = fileList?.[0];
    if (!file || !activeProjectId) return;
    setActionBusy(true);
    setActionError(null);
    setActionMessage(null);
    try {
      const src = await uploadPaperPdf(activeProjectId, paperId, file);
      setActionMessage(`Attached verified local PDF (${src.sha256.slice(0, 12)}...).`);
      await refreshPapers();
    } catch (err: unknown) {
      setActionError(err instanceof ApiProblemError ? err.message : "PDF upload failed.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleManualRegister(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProjectId || !manualTitle.trim()) return;
    setActionBusy(true);
    setActionError(null);
    setActionMessage(null);
    try {
      const parsedYear = /^\d{4}$/.test(manualYear.trim()) ? Number(manualYear.trim()) : undefined;
      const created = await registerProjectPaper(activeProjectId, {
        title: manualTitle.trim(),
        doi: manualDoi.trim() || undefined,
        year: parsedYear,
        user_selected: true,
      });
      setManualTitle("");
      setManualDoi("");
      setManualOpen(false);
      setSelectedPaperId(created.paper_id);
      setActionMessage(`Registered offline paper "${created.display_title}" (retraction check unknown).`);
      await refreshPapers();
    } catch (err: unknown) {
      setActionError(err instanceof ApiProblemError ? err.message : "Could not register manual paper.");
    } finally {
      setActionBusy(false);
    }
  }

  if (!unlocked) {
    return (
      <section data-testid="literature-vault" className="mx-auto max-w-4xl rounded-xl border border-[var(--border)] bg-[var(--surface)] p-8">
        <div className="flex items-center gap-3 text-[var(--warning)]">
          <Lock className="h-5 w-5" />
          <h1 className="text-xl font-semibold text-[var(--text)]">Unlock local session to access Literature Vault</h1>
        </div>
        <p className="mt-2 text-sm text-[var(--muted)]">
          Use <strong>Unlock session</strong> in the top bar with your local bootstrap token to inspect discovered papers, retraction status, and PDFs.
        </p>
      </section>
    );
  }

  return (
    <section data-testid="literature-vault" className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.18em] text-[var(--accent)]">
            UI-03 · Literature Vault
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-[var(--text)]">
            Paper Discovery, Screening & Lawful Acquisition
          </h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Exact selected-paper resolution, multi-provider OA provenance, retraction governance, and immutable PDF verification.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <label htmlFor="vault-project-select" className="font-mono text-xs text-[var(--muted)]">
            Project
          </label>
          <select
            id="vault-project-select"
            value={activeProjectId ?? ""}
            onChange={(e) => router.push(`/library/?project=${encodeURIComponent(e.target.value)}`)}
            className="rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-sm text-[var(--text)]"
          >
            {projects.length === 0 ? <option value="">No projects yet</option> : null}
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                {p.display_name} ({p.slug})
              </option>
            ))}
          </select>
        </div>
      </header>

      <form
        onSubmit={handleDiscover}
        className="grid gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 md:grid-cols-[1.2fr_1fr_auto]"
      >
        <div>
          <label htmlFor="discover-query-input" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--muted)]">
            Academic search query
          </label>
          <input
            id="discover-query-input"
            value={discoveryQuery}
            onChange={(e) => setDiscoveryQuery(e.target.value)}
            placeholder="e.g., device-free Wi-Fi CSI human presence detection"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm text-[var(--text)]"
          />
        </div>
        <div>
          <label htmlFor="selected-paper-input" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--muted)]">
            Optional selected paper (DOI / Title / URL)
          </label>
          <input
            id="selected-paper-input"
            value={selectedDoiOrTitle}
            onChange={(e) => setSelectedDoiOrTitle(e.target.value)}
            placeholder="e.g., 10.1145/3292500.3330919"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm text-[var(--text)]"
          />
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <button
            type="submit"
            disabled={!activeProjectId || actionBusy}
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[var(--accent-fg)] disabled:opacity-50"
          >
            <Sparkles className="h-4 w-4" />
            <span>Discover &amp; Screen</span>
          </button>
          <button
            type="button"
            disabled={!activeProjectId || actionBusy}
            onClick={() => setManualOpen((v) => !v)}
            className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-2 text-sm font-medium text-[var(--text)] hover:border-[var(--accent)]"
          >
            Add offline paper
          </button>
        </div>
      </form>

      {manualOpen ? (
        <form
          onSubmit={handleManualRegister}
          data-testid="manual-paper-form"
          className="grid gap-3 rounded-xl border border-[var(--accent)]/40 bg-[var(--surface)] p-4 md:grid-cols-[1.4fr_1fr_100px_auto]"
        >
          <div>
            <label htmlFor="manual-paper-title" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--muted)]">
              Paper title
            </label>
            <input
              id="manual-paper-title"
              required
              minLength={3}
              value={manualTitle}
              onChange={(e) => setManualTitle(e.target.value)}
              placeholder="e.g., Indoor Wi-Fi CSI Occupancy Calibration"
              className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-sm text-[var(--text)]"
            />
          </div>
          <div>
            <label htmlFor="manual-paper-doi" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--muted)]">
              Optional DOI
            </label>
            <input
              id="manual-paper-doi"
              value={manualDoi}
              onChange={(e) => setManualDoi(e.target.value)}
              placeholder="10.1000/..."
              className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-sm text-[var(--text)]"
            />
          </div>
          <div>
            <label htmlFor="manual-paper-year" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--muted)]">
              Year
            </label>
            <input
              id="manual-paper-year"
              value={manualYear}
              onChange={(e) => setManualYear(e.target.value)}
              className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-sm text-[var(--text)]"
            />
          </div>
          <div className="flex items-end">
            <button
              type="submit"
              disabled={actionBusy}
              className="rounded-lg bg-[var(--accent)] px-4 py-1.5 text-sm font-medium text-[var(--accent-fg)]"
            >
              Register paper
            </button>
          </div>
        </form>
      ) : null}

      {actionMessage ? (
        <div data-testid="vault-status-banner" className="rounded-lg border border-[var(--success)]/40 bg-[var(--success)]/10 px-4 py-2.5 text-sm text-[var(--success)]">
          {actionMessage}
        </div>
      ) : null}
      {actionError ? (
        <div data-testid="vault-error-banner" role="alert" className="rounded-lg border border-[var(--danger)]/50 bg-[var(--danger)]/10 px-4 py-2.5 text-sm text-[var(--danger)]">
          {actionError}
        </div>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          {[
            { value: "", label: `All (${papersQuery.data?.total ?? papers.length})` },
            { value: "included", label: "Included" },
            { value: "acquired", label: "Acquired" },
            { value: "ambiguous", label: "Ambiguous" },
            { value: "retracted_excluded", label: "Retracted" },
          ].map((tab) => (
            <button
              key={tab.label}
              type="button"
              onClick={() => setStatusFilter(tab.value)}
              className={`rounded-md px-3 py-1 text-xs font-medium ${
                statusFilter === tab.value
                  ? "bg-[var(--accent)] text-[var(--accent-fg)]"
                  : "border border-[var(--border)] text-[var(--muted)] hover:text-[var(--text)]"
              }`}
            >
              {tab.label}
            </button>
          ))}
          <label className="ml-2 inline-flex items-center gap-1.5 text-xs text-[var(--text)]">
            <input
              type="checkbox"
              checked={selectedOnly}
              onChange={(e) => setSelectedOnly(e.target.checked)}
              className="rounded border-[var(--border)]"
            />
            <span>Pinned only</span>
          </label>
        </div>

        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[var(--muted)]" />
          <input
            aria-label="Filter papers"
            value={searchTerm}
            onChange={(e) => setSearchTerm(e.target.value)}
            placeholder="Filter title or DOI..."
            className="rounded-lg border border-[var(--border)] bg-[var(--bg)] py-1.5 pl-8 pr-3 text-xs text-[var(--text)]"
          />
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1.15fr_1fr]">
        <div className="space-y-2.5" data-testid="paper-list">
          {papers.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[var(--border)] bg-[var(--surface)] p-8 text-center text-sm text-[var(--muted)]">
              No papers recorded for this project yet. Run <strong>Discover &amp; Screen</strong> above or create a project with selected DOIs/titles.
            </div>
          ) : (
            papers.map((paper) => {
              const isSelected = activePaper?.paper_id === paper.paper_id;
              const badge = RETRACTION_BADGE[paper.retraction_status] ?? RETRACTION_BADGE.unknown;
              return (
                <button
                  key={paper.paper_id}
                  type="button"
                  data-testid={`paper-card-${paper.paper_id}`}
                  onClick={() => {
                    setSelectedPaperId(paper.paper_id);
                    setActionError(null);
                  }}
                  className={`w-full rounded-xl border p-4 text-left transition-colors ${
                    isSelected
                      ? "border-[var(--accent)] bg-[var(--surface-raised)]"
                      : "border-[var(--border)] bg-[var(--surface)] hover:border-[var(--accent)]/60"
                  }`}
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <h2 className="text-sm font-semibold text-[var(--text)]">
                      {paper.display_title}
                    </h2>
                    <span className="rounded px-2 py-0.5 font-mono text-[10px] uppercase border border-[var(--border)] text-[var(--accent)]">
                      {paper.status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[var(--muted)]">
                    {paper.authors.length ? paper.authors.slice(0, 3).join(", ") : "Unknown authors"}
                    {paper.year ? ` · ${paper.year}` : ""}
                    {paper.venue ? ` · ${paper.venue}` : ""}
                  </p>
                  <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px]">
                    {paper.user_selected ? (
                      <span className="inline-flex items-center gap-1 rounded border border-[var(--accent)]/50 bg-[var(--accent)]/10 px-2 py-0.5 text-[var(--accent)]">
                        <Pin className="h-3 w-3" /> Selected
                      </span>
                    ) : null}
                    <span className={`inline-flex items-center rounded border px-2 py-0.5 ${badge.tone}`}>
                      {badge.label}
                    </span>
                    {paper.normalized_doi ? (
                      <span className="font-mono text-[10px] text-[var(--muted)]">
                        DOI: {paper.normalized_doi}
                      </span>
                    ) : null}
                    {paper.sources.length > 0 ? (
                      <span className="inline-flex items-center gap-1 text-[var(--success)]">
                        <CheckCircle2 className="h-3 w-3" /> PDF Stored
                      </span>
                    ) : null}
                  </div>
                </button>
              );
            })
          )}
        </div>

        <aside
          data-testid="paper-inspector"
          className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-4 h-fit"
        >
          {!activePaper ? (
            <div className="flex items-center gap-2 text-sm text-[var(--muted)]">
              <BookOpen className="h-4 w-4" />
              <span>Select a paper to inspect metadata, OA provenance, and PDF verification.</span>
            </div>
          ) : (
            <>
              <div>
                <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent)]">
                  Paper Inspector
                </p>
                <h2 className="mt-1 text-lg font-semibold text-[var(--text)]">
                  {activePaper.display_title}
                </h2>
                {activePaper.screening_reason ? (
                  <p className="mt-1 text-xs text-[var(--muted)]">{activePaper.screening_reason}</p>
                ) : null}
              </div>

              {activePaper.abstract ? (
                <p className="rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs leading-relaxed text-[var(--muted)]">
                  {activePaper.abstract}
                </p>
              ) : null}

              {activePaper.status === "ambiguous" && activePaper.ambiguity_candidates.length > 0 ? (
                <div
                  data-testid="ambiguity-resolver"
                  className="rounded-lg border border-[var(--warning)]/50 bg-[var(--warning)]/10 p-3 space-y-2"
                >
                  <div className="flex items-center gap-2 text-xs font-semibold text-[var(--warning)]">
                    <HelpCircle className="h-4 w-4" />
                    <span>Ambiguous match — choose exact edition</span>
                  </div>
                  {activePaper.ambiguity_candidates.map((cand, idx) => (
                    <div
                      key={`${String(cand.normalized_doi ?? cand.display_title)}-${idx}`}
                      className="flex items-center justify-between gap-2 rounded border border-[var(--border)] bg-[var(--bg)] p-2 text-xs"
                    >
                      <div>
                        <p className="font-medium text-[var(--text)]">{String(cand.display_title ?? "Candidate")}</p>
                        <p className="font-mono text-[10px] text-[var(--muted)]">
                          {cand.normalized_doi ? `DOI ${String(cand.normalized_doi)}` : "No DOI"}
                          {cand.year ? ` · ${String(cand.year)}` : ""}
                        </p>
                      </div>
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() =>
                          handlePaperUpdate(
                            activePaper.paper_id,
                            { selected_candidate_index: idx },
                            "Confirmed exact candidate identity.",
                          )
                        }
                        className="shrink-0 rounded bg-[var(--accent)] px-2.5 py-1 text-xs font-medium text-[var(--accent-fg)]"
                      >
                        Confirm match
                      </button>
                    </div>
                  ))}
                </div>
              ) : null}

              {activePaper.retraction_status === "retracted" ? (
                <div
                  data-testid="retraction-warning-box"
                  className="rounded-lg border border-[var(--danger)]/50 bg-[var(--danger)]/10 p-3 space-y-2"
                >
                  <div className="flex items-center gap-2 text-xs font-semibold text-[var(--danger)]">
                    <ShieldAlert className="h-4 w-4" />
                    <span>Retracted publication — excluded by default</span>
                  </div>
                  <p className="text-xs text-[var(--text)]">
                    To pin this retracted work for historical/negative-evidence study, provide an explicit scientific justification (&ge; 8 characters).
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <input
                      aria-label="Retraction override reason"
                      value={overrideReason}
                      onChange={(e) => setOverrideReason(e.target.value)}
                      placeholder="Scientific justification for retaining retracted work..."
                      className="min-w-[200px] flex-1 rounded border border-[var(--border)] bg-[var(--bg)] px-2.5 py-1.5 text-xs text-[var(--text)]"
                    />
                    <button
                      type="button"
                      disabled={actionBusy}
                      onClick={() =>
                        handlePaperUpdate(
                          activePaper.paper_id,
                          {
                            user_selected: true,
                            status: "included",
                            retraction_override_reason: overrideReason,
                          },
                          "Retracted work pinned with explicit override rationale.",
                        )
                      }
                      className="rounded border border-[var(--danger)] px-3 py-1.5 text-xs font-medium text-[var(--danger)]"
                    >
                      Pin with override
                    </button>
                  </div>
                </div>
              ) : (
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() =>
                      handlePaperUpdate(
                        activePaper.paper_id,
                        { status: "included", user_selected: !activePaper.user_selected },
                        activePaper.user_selected ? "Unpinned selected paper." : "Pinned paper as user-selected.",
                      )
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)]"
                  >
                    <Pin className="h-3.5 w-3.5" />
                    <span>{activePaper.user_selected ? "Unpin" : "Pin selected"}</span>
                  </button>
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() =>
                      handlePaperUpdate(
                        activePaper.paper_id,
                        { status: activePaper.status === "excluded" ? "included" : "excluded" },
                        activePaper.status === "excluded" ? "Re-included paper." : "Excluded paper from corpus.",
                      )
                    }
                    className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)]"
                  >
                    {activePaper.status === "excluded" ? "Re-include" : "Exclude"}
                  </button>
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => handleAcquire(activePaper.paper_id)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-[var(--accent-fg)]"
                  >
                    <Download className="h-3.5 w-3.5" />
                    <span>Acquire OA PDF</span>
                  </button>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)]">
                    <FileUp className="h-3.5 w-3.5" />
                    <span>Attach Local PDF</span>
                    <input
                      type="file"
                      accept=".pdf,application/pdf"
                      className="sr-only"
                      onChange={(e) => handleLocalPdfUpload(activePaper.paper_id, e.target.files)}
                    />
                  </label>
                </div>
              )}

              <div className="space-y-1.5">
                <h3 className="font-mono text-[11px] uppercase tracking-wider text-[var(--muted)]">
                  Candidate Locations &amp; Provenance ({activePaper.locations.length})
                </h3>
                {activePaper.locations.length === 0 ? (
                  <p className="text-xs text-[var(--muted)]">No public OA URLs recorded; attach a lawful local PDF or request a waiver if selected.</p>
                ) : (
                  <ul className="space-y-1.5">
                    {activePaper.locations.map((loc) => (
                      <li
                        key={loc.location_id}
                        className="rounded border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[11px] text-[var(--accent)]">
                            {loc.provider_id} · {loc.url_type.toUpperCase()} · {loc.access_status}
                          </span>
                          {loc.declared_license ? (
                            <span className="font-mono text-[10px] text-[var(--success)]">
                              {loc.declared_license}
                            </span>
                          ) : null}
                        </div>
                        <p className="mt-1 truncate font-mono text-[11px] text-[var(--muted)]">
                          {loc.resolved_url}
                        </p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {activePaper.retraction_status === "unknown" ? (
                <div className="flex items-start gap-2 rounded border border-[var(--border)] bg-[var(--bg)] p-2.5 text-[11px] text-[var(--muted)]">
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[var(--warning)]" />
                  <span>
                    Retraction status is <strong>unknown</strong> (provider metadata did not supply a definitive clean flag; never treated as verified clean).
                  </span>
                </div>
              ) : null}

              {activePaper.sources.length > 0 ? (
                <PdfPreviewCanvas
                  key={activePaper.sources[0].source_id}
                  projectId={activeProjectId!}
                  source={activePaper.sources[0]}
                />
              ) : null}

              <RankedExemplarVerifier projectId={activeProjectId!} paper={activePaper} />
            </>
          )}
        </aside>
      </div>
    </section>
  );
}

function RankedExemplarVerifier({
  projectId,
  paper,
}: {
  projectId: string;
  paper: PaperRecordSummary;
}) {
  const queryClient = useQueryClient();
  const [venueInput, setVenueInput] = useState<string>(paper.venue || "MobiCom");
  const [lastVerdict, setLastVerdict] = useState<Record<string, unknown> | null>(null);
  const [busy, setBusy] = useState<boolean>(false);

  const styleQuery = useQuery({
    queryKey: ["style-overview", projectId],
    queryFn: () => fetchStyleOverview(projectId),
  });
  const matching = (styleQuery.data?.exemplars ?? []).find(
    (e) => (e as { paper_id: string }).paper_id === paper.paper_id,
  ) as { rank?: string; eligibility_status?: string; rejection_reason?: string } | undefined;

  async function handleVerify() {
    setBusy(true);
    try {
      const res = await verifyStyleExemplar(projectId, {
        paper_id: paper.paper_id,
        venue_name: venueInput.trim() || paper.venue || "Unknown",
        publication_year: paper.year,
      });
      setLastVerdict(res);
      await queryClient.invalidateQueries({ queryKey: ["style-overview", projectId] });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-xs"
      data-testid="exemplar-verifier"
    >
      <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent)]">
        Scriptorium · ICORE2026 Exemplar Check
      </p>
      <div className="flex gap-2">
        <input
          aria-label="Exemplar venue"
          value={venueInput}
          onChange={(e) => setVenueInput(e.target.value)}
          className="flex-1 rounded border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs text-[var(--text)]"
        />
        <button
          type="button"
          disabled={busy}
          onClick={handleVerify}
          className="rounded border border-[var(--accent)]/40 bg-[var(--accent)]/15 px-3 py-1 font-medium text-[var(--accent)]"
        >
          Verify Exemplar Rank
        </button>
      </div>
      {(lastVerdict || matching) && (
        <div className="font-mono text-[11px] text-[var(--text)]">
          Rank: {String((lastVerdict ?? matching)?.rank ?? "UNKNOWN")} · Status:{" "}
          {String((lastVerdict ?? matching)?.eligibility_status ?? "unverified")}
          {(lastVerdict ?? matching)?.rejection_reason
            ? ` (${String((lastVerdict ?? matching)?.rejection_reason)})`
            : ""}
        </div>
      )}
    </div>
  );
}

export default function LibraryPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl rounded-xl border border-[var(--border)] bg-[var(--surface)] p-8 font-mono text-sm text-[var(--muted)]">
          Loading Literature Vault...
        </div>
      }
    >
      <LiteratureVaultInner />
    </Suspense>
  );
}
