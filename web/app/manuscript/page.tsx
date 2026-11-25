"use client";

import React, { Suspense, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  FileCode2,
  GitCompare,
  Lock,
  Plus,
  Save,
  ShieldCheck,
} from "lucide-react";
import {
  ApiProblemError,
  buildStyleProfile,
  decideStyleProfile,
  fetchManuscriptOverview,
  fetchProjects,
  fetchSectionDetail,
  fetchStyleOverview,
  generateManuscriptFigure,
  saveManuscriptSection,
  useSessionUnlocked,
  type ManuscriptOverviewResponse,
  type ManuscriptSectionDetailResponse,
} from "@/lib/api";

const SECTION_KINDS = [
  { id: "introduction", label: "Introduction" },
  { id: "methodology", label: "Methodology" },
  { id: "results", label: "Results" },
  { id: "discussion", label: "Discussion" },
  { id: "limitations", label: "Limitations" },
] as const;

type SectionKindOption = (typeof SECTION_KINDS)[number]["id"];

const DEFAULT_TITLES: Record<SectionKindOption, string> = {
  introduction: "Introduction",
  methodology: "Experimental Methodology",
  results: "Experimental Results",
  discussion: "Discussion",
  limitations: "Scope & Limitations",
};

interface InitialFormState {
  title: string;
  proseText: string;
  evidenceIds: string[];
  resultIds: string[];
  figureId: string | null;
  limitationText: string;
  isSynthetic: boolean;
  expectedRevisionId: string | null;
}

function deriveInitialFormState(
  kind: SectionKindOption,
  detail: ManuscriptSectionDetailResponse | null,
): InitialFormState {
  const defaults: InitialFormState = {
    title: DEFAULT_TITLES[kind],
    proseText:
      "Deterministic analysis over the registered project dataset reports baseline metrics anchored in verified experiment artifacts.",
    evidenceIds: [],
    resultIds: [],
    figureId: null,
    limitationText:
      "Findings remain scoped to the registered local cohort and require external validation prior to broader generalization.",
    isSynthetic: true,
    expectedRevisionId: null,
  };
  if (!detail) return defaults;

  const doc = detail.document as {
    title?: string;
    is_synthetic?: boolean;
    blocks?: Array<Record<string, unknown>>;
  };
  const blocks = doc.blocks ?? [];
  const firstPara = blocks.find((b) => b.kind === "paragraph") as
    | { runs?: Array<Record<string, unknown>> }
    | undefined;
  let prose = defaults.proseText;
  let evIds: string[] = [];
  let resIds: string[] = [];
  if (firstPara?.runs) {
    const joined = firstPara.runs
      .filter((r) => r.kind === "text")
      .map((r) => String(r.text ?? ""))
      .join(" ")
      .trim();
    if (joined) prose = joined;
    evIds = firstPara.runs
      .filter((r) => r.kind === "citation")
      .flatMap((r) => (Array.isArray(r.evidence_ids) ? (r.evidence_ids as string[]) : []));
    resIds = firstPara.runs
      .filter((r) => r.kind === "result")
      .map((r) => String(r.result_id));
  }
  const fig = blocks.find((b) => b.kind === "figure_ref") as { artifact_id?: string } | undefined;
  const lim = blocks.find((b) => b.kind === "limitation") as { text?: string } | undefined;
  return {
    title: doc.title || defaults.title,
    proseText: prose,
    evidenceIds: evIds,
    resultIds: resIds,
    figureId: fig?.artifact_id ?? null,
    limitationText: lim?.text || defaults.limitationText,
    isSynthetic: Boolean(doc.is_synthetic),
    expectedRevisionId: detail.revision_id,
  };
}

function ManuscriptSectionComposer({
  activeProjectId,
  activeKind,
  initialDetail,
  overview,
  onStatus,
  onError,
}: {
  activeProjectId: string;
  activeKind: SectionKindOption;
  initialDetail: ManuscriptSectionDetailResponse | null;
  overview: ManuscriptOverviewResponse | undefined;
  onStatus: (msg: string | null) => void;
  onError: (msg: string | null) => void;
}) {
  const queryClient = useQueryClient();
  const initial = useMemo(
    () => deriveInitialFormState(activeKind, initialDetail),
    [activeKind, initialDetail],
  );

  const [sectionTitle, setSectionTitle] = useState<string>(initial.title);
  const [proseText, setProseText] = useState<string>(initial.proseText);
  const [selectedEvidenceIds, setSelectedEvidenceIds] = useState<string[]>(initial.evidenceIds);
  const [selectedResultIds, setSelectedResultIds] = useState<string[]>(initial.resultIds);
  const [attachedFigureId, setAttachedFigureId] = useState<string | null>(initial.figureId);
  const [limitationText, setLimitationText] = useState<string>(initial.limitationText);
  const [isSynthetic, setIsSynthetic] = useState<boolean>(initial.isSynthetic);
  const [expectedRevisionId, setExpectedRevisionId] = useState<string | null>(initial.expectedRevisionId);
  const [busy, setBusy] = useState<boolean>(false);

  const editor = useEditor({
    extensions: [StarterKit],
    content: `<p>${initial.proseText.replace(/</g, "&lt;")}</p>`,
    immediatelyRender: false,
    editorProps: {
      attributes: {
        "aria-label": "Manuscript section body editor",
      },
    },
    onUpdate: ({ editor: ed }) => {
      setProseText(ed.getText());
    },
  });

  const evidenceList = overview?.verified_evidence ?? [];
  const resultsList = overview?.experiment_results ?? [];
  const pngFigures = useMemo(
    () => (overview?.figures ?? []).filter((f) => f.kind === "figure_png"),
    [overview],
  );

  function toggleEvidence(evId: string) {
    setSelectedEvidenceIds((prev) =>
      prev.includes(evId) ? prev.filter((x) => x !== evId) : [...prev, evId],
    );
  }

  function toggleResult(resId: string) {
    setSelectedResultIds((prev) =>
      prev.includes(resId) ? prev.filter((x) => x !== resId) : [...prev, resId],
    );
  }

  async function handleGenerateFigure() {
    setBusy(true);
    onError(null);
    onStatus(null);
    try {
      const fig = await generateManuscriptFigure(activeProjectId, {
        result_ids: selectedResultIds.length > 0 ? selectedResultIds : null,
        title: `${sectionTitle} Metrics`,
      });
      setAttachedFigureId(fig.png_artifact_id);
      await queryClient.invalidateQueries({ queryKey: ["manuscript-overview", activeProjectId] });
      onStatus(
        `Generated deterministic figure (${fig.png_artifact_id.slice(0, 8)}, ${fig.result_ids.length} result(s)).`,
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : "Figure generation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveSection() {
    setBusy(true);
    onError(null);
    onStatus(null);
    try {
      const runs: Record<string, unknown>[] = [
        { kind: "text", text: proseText.trim() || "Section draft." },
      ];
      if (selectedResultIds.length > 0) {
        runs.push({ kind: "text", text: " Reported metric value: " });
        runs.push({ kind: "result", result_id: selectedResultIds[0], format: "decimal_2" });
        runs.push({ kind: "text", text: "." });
      }
      if (selectedEvidenceIds.length > 0) {
        runs.push({ kind: "text", text: " Grounded literature reference: " });
        runs.push({ kind: "citation", evidence_ids: selectedEvidenceIds });
        runs.push({ kind: "text", text: "." });
      }

      const blocks: Record<string, unknown>[] = [
        {
          block_id: `${activeKind}-h1`,
          kind: "heading",
          level: 1,
          text: sectionTitle.trim() || "Untitled Section",
        },
        {
          block_id: `${activeKind}-p1`,
          kind: "paragraph",
          runs,
          claim_ids: [],
        },
      ];
      if (attachedFigureId) {
        blocks.push({
          block_id: `${activeKind}-fig1`,
          kind: "figure_ref",
          artifact_id: attachedFigureId,
          label: "Figure 1",
          caption: "Deterministic metrics generated from registered SQLite results.",
          is_synthetic: isSynthetic,
        });
      }
      if (limitationText.trim()) {
        blocks.push({
          block_id: `${activeKind}-lim1`,
          kind: "limitation",
          text: limitationText.trim(),
        });
      }

      const saved = await saveManuscriptSection(activeProjectId, activeKind, {
        section_kind: activeKind,
        title: sectionTitle.trim() || "Untitled Section",
        is_synthetic: isSynthetic,
        blocks,
        expected_revision_id: expectedRevisionId,
        check_concurrency: true,
      });
      setExpectedRevisionId(saved.revision_id);
      await queryClient.invalidateQueries({ queryKey: ["manuscript-overview", activeProjectId] });
      await queryClient.invalidateQueries({
        queryKey: ["manuscript-section", activeProjectId, activeKind],
      });
      onStatus(
        `Saved section revision ${saved.revision_id.slice(0, 8)} (+${saved.diff_added_lines}/-${saved.diff_removed_lines} lines). Prior final approvals invalidated.`,
      );
    } catch (err) {
      if (err instanceof ApiProblemError && err.status === 409) {
        onError(`Revision conflict: ${err.message}`);
      } else {
        onError(err instanceof Error ? err.message : "Failed to save section.");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="space-y-4 lg:col-span-7">
        <section className="space-y-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
              <FileCode2 className="h-4 w-4 text-[var(--accent)]" />
              Section AST Composer
            </h2>
            <span className="font-mono text-[11px] text-[var(--muted)]">
              rev: {expectedRevisionId ? expectedRevisionId.slice(0, 8) : "new"} · hash:{" "}
              {overview?.manuscript_hash.slice(0, 12) ?? "none"}
            </span>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-[var(--text)]" htmlFor="section-title-input">
              Section Title
            </label>
            <input
              id="section-title-input"
              value={sectionTitle}
              onChange={(e) => setSectionTitle(e.target.value)}
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-xs text-[var(--text)]"
            />
          </div>

          <div className="space-y-1.5">
            <span className="text-xs font-medium text-[var(--text)]">
              Prose Body (TipTap Rich Editor)
            </span>
            <div
              data-testid="tiptap-editor-shell"
              className="min-h-[140px] rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 text-sm text-[var(--text)] [&_.ProseMirror]:min-h-[115px] [&_.ProseMirror]:outline-none"
            >
              <EditorContent editor={editor} />
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium text-[var(--text)]" htmlFor="limitation-block-input">
              Limitation Disclosure Block
            </label>
            <textarea
              id="limitation-block-input"
              rows={2}
              value={limitationText}
              onChange={(e) => setLimitationText(e.target.value)}
              className="w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] p-2.5 text-xs text-[var(--text)]"
            />
          </div>

          <label className="flex items-center gap-2 text-xs text-[var(--muted)]">
            <input
              type="checkbox"
              checked={isSynthetic}
              onChange={(e) => setIsSynthetic(e.target.checked)}
            />
            Disclose synthetic workspace fixture banner (required when citing synthetic fixture data)
          </label>

          <div className="flex flex-wrap gap-3 pt-1">
            <button
              type="button"
              disabled={busy}
              onClick={handleSaveSection}
              className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2 text-xs font-medium text-[var(--accent-fg)] hover:opacity-90 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              Save Section AST
            </button>
            <button
              type="button"
              disabled={busy || resultsList.length === 0}
              onClick={handleGenerateFigure}
              className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-2 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)] disabled:opacity-50"
            >
              <BarChart3 className="h-3.5 w-3.5 text-[var(--secondary)]" />
              Generate Metrics Figure
            </button>
          </div>
        </section>

        {initialDetail && (
          <section className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
            <div className="flex items-center justify-between">
              <h3 className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
                <GitCompare className="h-4 w-4 text-[var(--accent)]" />
                Rendered Markdown &amp; Revision Diff
              </h3>
              <span className="font-mono text-[11px] text-[var(--muted)]">
                +{initialDetail.diff_added_lines} / -{initialDetail.diff_removed_lines} lines
              </span>
            </div>
            <pre
              data-testid="rendered-markdown-preview"
              tabIndex={0}
              aria-label="Rendered markdown preview"
              className="max-h-48 overflow-auto whitespace-pre-wrap rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 font-mono text-[11px] text-[var(--text)]"
            >
              {initialDetail.rendered_markdown}
            </pre>
            {initialDetail.diff_unified && (
              <pre tabIndex={0} aria-label="Unified revision diff" className="max-h-36 overflow-auto whitespace-pre-wrap rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 font-mono text-[11px] text-[var(--muted)]">
                {initialDetail.diff_unified}
              </pre>
            )}
          </section>
        )}
      </div>

      <div className="space-y-4 lg:col-span-5">
        <section className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
            <Plus className="h-4 w-4 text-[var(--secondary)]" />
            Authoritative Experiment Results ({resultsList.length})
          </h2>
          <div tabIndex={0} role="region" aria-label="Authoritative experiment results" className="max-h-48 space-y-2 overflow-auto" data-testid="grounding-results-list">
            {resultsList.length === 0 ? (
              <p className="text-xs text-[var(--muted)]">
                No numeric results recorded yet. Run a recipe in Experiment Lab first.
              </p>
            ) : (
              resultsList.map((r) => (
                <label
                  key={r.result_id}
                  className="flex cursor-pointer items-center justify-between gap-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-2.5 text-xs"
                >
                  <span className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={selectedResultIds.includes(r.result_id)}
                      onChange={() => toggleResult(r.result_id)}
                    />
                    <span className="font-medium text-[var(--text)]">{r.metric}</span>
                  </span>
                  <span className="font-mono text-[var(--accent)]">
                    {String(r.value)} {r.units}
                  </span>
                </label>
              ))
            )}
          </div>
        </section>

        <section className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
            <BookOpen className="h-4 w-4 text-[var(--accent)]" />
            Span-Verified Citations ({evidenceList.length})
          </h2>
          <div tabIndex={0} role="region" aria-label="Span-verified citations" className="max-h-48 space-y-2 overflow-auto" data-testid="grounding-evidence-list">
            {evidenceList.length === 0 ? (
              <p className="text-xs text-[var(--muted)]">
                No span-verified evidence yet. Build chunks or approve evidence in Evidence Atlas.
              </p>
            ) : (
              evidenceList.map((ev) => (
                <label
                  key={ev.evidence_id}
                  className="flex cursor-pointer items-start gap-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-2.5 text-xs"
                >
                  <input
                    type="checkbox"
                    className="mt-0.5"
                    checked={selectedEvidenceIds.includes(ev.evidence_id)}
                    onChange={() => toggleEvidence(ev.evidence_id)}
                  />
                  <span className="line-clamp-2 text-[var(--text)]">{ev.exact_text}</span>
                </label>
              ))
            )}
          </div>
        </section>

        <section className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-[var(--text)]">
            <BarChart3 className="h-4 w-4 text-[var(--secondary)]" />
            Generated Matplotlib Figures ({pngFigures.length})
          </h2>
          {pngFigures.length === 0 ? (
            <p className="text-xs text-[var(--muted)]">
              Click &ldquo;Generate Metrics Figure&rdquo; to render deterministic PNG+SVG artifacts from SQLite metrics.
            </p>
          ) : (
            <div className="space-y-3" data-testid="generated-figures-list">
              {pngFigures.map((fig) => (
                <div
                  key={fig.artifact_id}
                  className="space-y-2 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-mono text-[var(--text)]">
                      PNG {fig.artifact_id.slice(0, 8)}
                    </span>
                    <label className="flex items-center gap-1.5 text-[var(--accent)]">
                      <input
                        type="checkbox"
                        checked={attachedFigureId === fig.artifact_id}
                        onChange={(e) =>
                          setAttachedFigureId(e.target.checked ? fig.artifact_id : null)
                        }
                      />
                      Attach to section
                    </label>
                  </div>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={`/api/v1/projects/${encodeURIComponent(activeProjectId)}/manuscript/figures/${encodeURIComponent(fig.artifact_id)}/image`}
                    alt="Generated Matplotlib Metrics"
                    className="w-full rounded border border-[var(--border)] bg-white"
                  />
                </div>
              ))}
            </div>
          )}
        </section>

        <PublicationCraftPanel projectId={activeProjectId} onStatus={onStatus} onError={onError} />
      </div>
    </div>
  );
}

function PublicationCraftPanel({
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
  const styleData = styleQuery.data;
  const profiles = (styleData?.profiles ?? []) as Array<{
    profile_version_id: string;
    profile_hash: string;
    calibration_state: string;
    status: string;
  }>;
  const latestProfile = profiles[0] ?? null;
  const patterns = (styleData?.active_patterns ?? []) as Array<{
    pattern_id: string;
    section_role: string;
    ordered_moves: string[];
    recommendation: string;
    status: string;
  }>;

  async function handleBuildProfile() {
    setBusy(true);
    onError(null);
    try {
      const res = await buildStyleProfile(projectId, { allow_limited: true });
      await queryClient.invalidateQueries({ queryKey: ["style-overview", projectId] });
      onStatus(
        `Built WritingProfile ${String(res.profile_version_id)} (${String(res.calibration_state)}, ${String(res.pattern_count)} patterns).`,
      );
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to build profile.");
    } finally {
      setBusy(false);
    }
  }

  async function handleApproveProfile() {
    if (!latestProfile) return;
    setBusy(true);
    onError(null);
    try {
      await decideStyleProfile(projectId, latestProfile.profile_version_id, {
        decision: "approved",
        expected_profile_hash: latestProfile.profile_hash,
      });
      await queryClient.invalidateQueries({ queryKey: ["style-overview", projectId] });
      onStatus(`Approved WritingProfile ${latestProfile.profile_version_id}.`);
    } catch (err) {
      onError(err instanceof Error ? err.message : "Failed to approve profile.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className="space-y-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5"
      data-testid="publication-craft-panel"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-[var(--text)]">
          Publication Craft · Abstracted Style Patterns
        </h2>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={handleBuildProfile}
            className="rounded border border-[var(--border)] bg-[var(--surface-raised)] px-2.5 py-1 text-[11px] font-medium text-[var(--text)]"
          >
            Build Style Profile
          </button>
          {latestProfile?.status === "proposed" && (
            <button
              type="button"
              disabled={busy}
              onClick={handleApproveProfile}
              className="rounded bg-[var(--success)] px-2.5 py-1 text-[11px] font-medium text-[var(--bg)]"
            >
              Approve Profile
            </button>
          )}
        </div>
      </div>
      {latestProfile && (
        <div className="font-mono text-[11px] text-[var(--accent)]">
          Profile: {latestProfile.profile_version_id} · calibration={latestProfile.calibration_state} · status=
          {latestProfile.status}
        </div>
      )}
      <div tabIndex={0} role="region" aria-label="Rhetorical pattern cards" className="max-h-40 space-y-2 overflow-auto text-xs">
        {patterns.slice(0, 4).map((pat) => (
          <div
            key={`${pat.pattern_id}-${pat.section_role}`}
            className="rounded border border-[var(--border)] bg-[var(--bg)] p-2.5"
          >
            <div className="font-mono text-[11px] text-[var(--secondary)]">
              [{pat.section_role}] {pat.ordered_moves.join(" → ")}
            </div>
            <p className="mt-1 text-[11px] text-[var(--muted)]">{pat.recommendation}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

function ManuscriptStudioInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const unlocked = useSessionUnlocked();

  const urlProjectId = searchParams.get("project");
  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
    enabled: unlocked,
  });

  const projects = projectsQuery.data?.items ?? [];
  const activeProjectId = urlProjectId || projects[0]?.project_id || null;

  const [activeKind, setActiveKind] = useState<SectionKindOption>("results");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const overviewQuery = useQuery({
    queryKey: ["manuscript-overview", activeProjectId],
    queryFn: () => fetchManuscriptOverview(activeProjectId!),
    enabled: Boolean(activeProjectId && unlocked),
  });

  const overview = overviewQuery.data;
  const sectionExists = Boolean(
    overview?.sections?.some((s) => s.section_id === activeKind),
  );

  const detailQuery = useQuery({
    queryKey: ["manuscript-section", activeProjectId, activeKind],
    queryFn: () => fetchSectionDetail(activeProjectId!, activeKind),
    enabled: Boolean(activeProjectId && unlocked && sectionExists),
    retry: false,
  });

  return (
    <div className="mx-auto max-w-6xl space-y-6" data-testid="manuscript-studio">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-[var(--border)] pb-5">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-[var(--accent)]">
            UI-06 · Manuscript Studio
          </p>
          <h1 className="mt-1 font-serif text-3xl tracking-tight text-[var(--text)]">
            Structured AST Authoring &amp; Grounded Citations
          </h1>
          <p className="mt-2 max-w-3xl text-sm text-[var(--muted)]">
            Author section ASTs with deterministic TipTap prose, bind span-verified citations and SQLite
            numeric results, generate reproducible Matplotlib charts, and inspect revision diffs.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {projects.length > 0 && (
            <select
              aria-label="Active project"
              value={activeProjectId ?? ""}
              onChange={(e) => {
                router.push(`/manuscript/?project=${encodeURIComponent(e.target.value)}`);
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
              href={`/review/?project=${encodeURIComponent(activeProjectId)}`}
              className="inline-flex items-center gap-2 rounded-lg border border-[var(--accent)]/40 bg-[var(--accent)]/10 px-3 py-2 text-xs font-medium text-[var(--accent)] hover:bg-[var(--accent)]/20"
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              Open Review Tribunal
            </Link>
          )}
        </div>
      </header>

      {!unlocked && (
        <div className="rounded-xl border border-[var(--warning)]/40 bg-[var(--warning)]/10 p-4 text-sm text-[var(--text)]">
          <div className="flex items-center gap-2 font-medium">
            <Lock className="h-4 w-4 text-[var(--warning)]" />
            Session locked — unlock with bootstrap token in the top bar to author sections.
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

      {unlocked && activeProjectId && (
        <>
          <div className="flex flex-wrap gap-2">
            {SECTION_KINDS.map((sk) => {
              const persisted = (overview?.sections ?? []).some((s) => s.section_id === sk.id);
              return (
                <button
                  key={sk.id}
                  type="button"
                  onClick={() => {
                    setActiveKind(sk.id);
                    setStatusMessage(null);
                    setErrorMessage(null);
                  }}
                  className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                    activeKind === sk.id
                      ? "border-[var(--accent)] bg-[var(--accent)]/15 text-[var(--accent)]"
                      : "border-[var(--border)] bg-[var(--surface)] text-[var(--text)] hover:border-[var(--accent)]/40"
                  }`}
                >
                  {sk.label}
                  {persisted ? " · saved" : ""}
                </button>
              );
            })}
          </div>

          <ManuscriptSectionComposer
            key={`${activeProjectId}:${activeKind}:${detailQuery.data?.revision_id ?? "new"}`}
            activeProjectId={activeProjectId}
            activeKind={activeKind}
            initialDetail={detailQuery.data ?? null}
            overview={overview}
            onStatus={setStatusMessage}
            onError={setErrorMessage}
          />
        </>
      )}
    </div>
  );
}

export default function ManuscriptPage() {
  return (
    <Suspense
      fallback={<div className="p-6 text-sm text-[var(--muted)]">Loading Manuscript Studio...</div>}
    >
      <ManuscriptStudioInner />
    </Suspense>
  );
}
