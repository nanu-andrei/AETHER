"use client";

import { useSyncExternalStore } from "react";
import type { components } from "./openapi-types";

export type HealthSummary = components["schemas"]["HealthResponse"];
export type CapabilitiesSummary = components["schemas"]["CapabilitiesResponse"];
export type ProjectSummary = components["schemas"]["ProjectSummary"];
export type RunSummary = components["schemas"]["RunSummary"];
export type RunDetailResponse = components["schemas"]["RunDetailResponse"];
export type StageAttemptSummary = components["schemas"]["StageAttemptSummary"];
export type ApprovalRecord = components["schemas"]["ApprovalRecord"];
export type EvidenceSummary = components["schemas"]["EvidenceSummary"];
export type ExperimentResultSummary = components["schemas"]["ExperimentResultSummary"];
export type SectionSummary = components["schemas"]["SectionSummary"];
export type SampleSetupResponse = components["schemas"]["SampleSetupResponse"];
export type BootstrapResponse = components["schemas"]["BootstrapResponse"];
export type SessionStatusResponse = components["schemas"]["SessionStatusResponse"];
export type PaperLocationSummary = components["schemas"]["PaperLocationSummary"];
export type PaperVersionSummary = components["schemas"]["PaperVersionSummary"];
export type SourceSummary = components["schemas"]["SourceSummary"];
export type PaperRecordSummary = components["schemas"]["PaperRecordSummary"];
export type PaperListResponse = components["schemas"]["PaperListResponse"];
export type DiscoverResponse = components["schemas"]["DiscoverResponse"];
export type AcquireResponse = components["schemas"]["AcquireResponse"];
export type RetrievalHitSummary = components["schemas"]["RetrievalHitSummary"];
export type RetrievalSearchResponse = components["schemas"]["RetrievalSearchResponse"];
export type CollectionStatusSummary = components["schemas"]["CollectionStatusSummary"];
export type RetrievalStatusResponse = components["schemas"]["RetrievalStatusResponse"];
export type IndexRebuildResponse = components["schemas"]["IndexRebuildResponse"];
export type ChunkContextResponse = components["schemas"]["ChunkContextResponse"];
export type ResearchInventoryResponse = components["schemas"]["ResearchInventoryResponse"];
export type ExperimentRunResponse = components["schemas"]["ExperimentRunResponse"];
export type StagedClaimSummary = components["schemas"]["StagedClaimSummary"];
export type LiteratureMatrixEntry = components["schemas"]["LiteratureMatrixEntry"];
export type ContributionSummary = components["schemas"]["ContributionSummary"];
export type SectionRevisionItem = components["schemas"]["SectionRevisionItem"];
export type ManuscriptSectionDetailResponse = components["schemas"]["ManuscriptSectionDetailResponse"];
export type ManuscriptOverviewResponse = components["schemas"]["ManuscriptOverviewResponse"];
export type FigureGenerateResponse = components["schemas"]["FigureGenerateResponse"];
export type ReviewIssueSummary = components["schemas"]["ReviewIssueSummary"];
export type ReviewOverviewResponse = components["schemas"]["ReviewOverviewResponse"];
export type ExportBundleResponse = components["schemas"]["ExportBundleResponse"];
export type GraphStatusResponse = components["schemas"]["GraphStatusResponse"];
export type GraphNeighborhoodResponse = components["schemas"]["GraphNeighborhoodResponse"];
export type MemoryOverviewResponse = components["schemas"]["MemoryOverviewResponse"];
export type ObsidianExportResponse = components["schemas"]["ObsidianExportResponse"];
export type MemoryContextSummary = components["schemas"]["MemoryContext"];
export type StyleOverviewResponse = components["schemas"]["StyleOverviewResponse"];

export class ApiProblemError extends Error {
  status: number;
  code: string;
  retryable: boolean;
  fieldErrors?: Record<string, string> | null;

  constructor(payload: {
    status: number;
    code: string;
    detail: string;
    retryable?: boolean;
    field_errors?: Record<string, string> | null;
  }) {
    super(payload.detail);
    this.name = "ApiProblemError";
    this.status = payload.status;
    this.code = payload.code;
    this.retryable = Boolean(payload.retryable);
    this.fieldErrors = payload.field_errors ?? null;
  }
}

let memoryCsrfToken: string | null = null;
const sessionListeners = new Set<() => void>();

export function getCsrfToken(): string | null {
  return memoryCsrfToken;
}

export function setCsrfToken(token: string | null): void {
  memoryCsrfToken = token;
  sessionListeners.forEach((listener) => listener());
}

export function subscribeSessionChange(listener: () => void): () => void {
  sessionListeners.add(listener);
  return () => {
    sessionListeners.delete(listener);
  };
}

export function useSessionUnlocked(): boolean {
  return useSyncExternalStore(
    subscribeSessionChange,
    () => Boolean(memoryCsrfToken),
    () => false,
  );
}

async function parseErrorResponse(res: Response): Promise<never> {
  let body: Record<string, unknown> | null = null;
  try {
    body = (await res.json()) as Record<string, unknown>;
  } catch {
    body = null;
  }
  throw new ApiProblemError({
    status: res.status,
    code: typeof body?.code === "string" ? body.code : `http_${res.status}`,
    detail:
      typeof body?.detail === "string"
        ? body.detail
        : `Request failed with HTTP ${res.status}`,
    retryable: Boolean(body?.retryable),
    field_errors:
      body?.field_errors && typeof body.field_errors === "object"
        ? (body.field_errors as Record<string, string>)
        : null,
  });
}

async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
  requiresCsrf = false,
): Promise<T> {
  const headers = new Headers(init.headers);
  if (requiresCsrf) {
    if (!memoryCsrfToken) {
      throw new ApiProblemError({
        status: 403,
        code: "session_locked",
        detail: "Local session is locked. Unlock session with your startup bootstrap token first.",
      });
    }
    headers.set("X-CSRF-Token", memoryCsrfToken);
  }
  const res = await fetch(path, {
    ...init,
    credentials: "include",
    headers,
  });
  if (!res.ok) {
    return parseErrorResponse(res);
  }
  return (await res.json()) as T;
}

export async function refreshSession(): Promise<SessionStatusResponse> {
  const res = await fetch("/api/v1/auth/session", {
    method: "GET",
    credentials: "include",
  });
  if (!res.ok) {
    setCsrfToken(null);
    return { authenticated: false, csrf_token: null, expires_at: null };
  }
  const data = (await res.json()) as SessionStatusResponse;
  if (data.authenticated && data.csrf_token) {
    setCsrfToken(data.csrf_token);
  } else {
    setCsrfToken(null);
  }
  return data;
}

export async function unlockWithBootstrapToken(token: string): Promise<BootstrapResponse> {
  const res = await fetch("/api/v1/auth/bootstrap", {
    method: "POST",
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      "X-AETHER-Bootstrap": token.trim(),
    },
    body: JSON.stringify({}),
  });
  if (!res.ok) {
    return parseErrorResponse(res);
  }
  const data = (await res.json()) as BootstrapResponse;
  setCsrfToken(data.csrf_token);
  return data;
}

export function fetchHealth(): Promise<HealthSummary> {
  return apiRequest<HealthSummary>("/api/v1/health");
}

export function fetchCapabilities(): Promise<CapabilitiesSummary> {
  return apiRequest<CapabilitiesSummary>("/api/v1/capabilities");
}

export function fetchProjects(): Promise<{ items: ProjectSummary[]; limit: number; offset: number }> {
  return apiRequest<{ items: ProjectSummary[]; limit: number; offset: number }>("/api/v1/projects");
}

export function fetchProject(projectId: string): Promise<ProjectSummary> {
  return apiRequest<ProjectSummary>(`/api/v1/projects/${encodeURIComponent(projectId)}`);
}

export function createProject(input: {
  slug: string;
  display_name: string;
  objective: string;
  language?: string;
}): Promise<ProjectSummary> {
  return apiRequest<ProjectSummary>(
    "/api/v1/projects",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function setupSampleProject(projectId: string): Promise<SampleSetupResponse> {
  return apiRequest<SampleSetupResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/sample`,
    { method: "POST" },
    true,
  );
}

export function fetchProjectRuns(projectId: string): Promise<{ items: RunSummary[] }> {
  return apiRequest<{ items: RunSummary[] }>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/runs`,
  );
}

export function startProjectRun(
  projectId: string,
  options: {
    pipeline_mode?: "vertical_slice" | "full";
    discover_online?: boolean;
    simulate_quota_hold?: boolean;
    use_docling?: boolean;
    idempotency_key?: string;
  } = {},
): Promise<RunSummary> {
  return apiRequest<RunSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/runs`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(options),
    },
    true,
  );
}

export function fetchRunDetail(projectId: string, runId: string): Promise<RunDetailResponse> {
  return apiRequest<RunDetailResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/runs/${encodeURIComponent(runId)}`,
  );
}

export function pauseProjectRun(projectId: string, runId: string): Promise<RunSummary> {
  return apiRequest<RunSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/runs/${encodeURIComponent(runId)}/pause`,
    { method: "POST" },
    true,
  );
}

export function resumeProjectRun(projectId: string, runId: string): Promise<RunSummary> {
  return apiRequest<RunSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/runs/${encodeURIComponent(runId)}/resume`,
    { method: "POST" },
    true,
  );
}

export function cancelProjectRun(projectId: string, runId: string): Promise<RunSummary> {
  return apiRequest<RunSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/runs/${encodeURIComponent(runId)}/cancel`,
    { method: "POST" },
    true,
  );
}

export function submitApprovalDecision(
  projectId: string,
  runId: string,
  input: {
    approval_id: string;
    decision: "approved" | "rejected";
    expected_target_hash: string;
    note?: string;
  },
): Promise<ApprovalRecord> {
  return apiRequest<ApprovalRecord>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/runs/${encodeURIComponent(runId)}/approvals`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function fetchProjectEvidence(projectId: string): Promise<{ items: EvidenceSummary[] }> {
  return apiRequest<{ items: EvidenceSummary[] }>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/evidence`,
  );
}

export function fetchProjectExperiments(
  projectId: string,
): Promise<{ items: ExperimentResultSummary[] }> {
  return apiRequest<{ items: ExperimentResultSummary[] }>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/experiments`,
  );
}

export function fetchProjectSections(projectId: string): Promise<{ items: SectionSummary[] }> {
  return apiRequest<{ items: SectionSummary[] }>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/sections`,
  );
}

export function fetchProjectPapers(
  projectId: string,
  params: {
    status?: string;
    user_selected?: boolean;
    search?: string;
    limit?: number;
    offset?: number;
  } = {},
): Promise<PaperListResponse> {
  const qs = new URLSearchParams();
  if (params.status) qs.set("status", params.status);
  if (typeof params.user_selected === "boolean") qs.set("user_selected", String(params.user_selected));
  if (params.search && params.search.trim()) qs.set("search", params.search.trim());
  if (params.limit) qs.set("limit", String(params.limit));
  if (params.offset) qs.set("offset", String(params.offset));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<PaperListResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/papers${suffix}`,
  );
}

export function discoverProjectPapers(
  projectId: string,
  input: {
    queries?: string[];
    selected_papers?: Array<{ title?: string; doi?: string; url?: string }>;
    providers?: Array<"openalex" | "semantic_scholar" | "crossref" | "arxiv">;
    limit_per_provider?: number;
  },
): Promise<DiscoverResponse> {
  return apiRequest<DiscoverResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/papers/discover`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function registerProjectPaper(
  projectId: string,
  input: {
    title: string;
    doi?: string;
    year?: number;
    authors?: string[];
    venue?: string;
    user_selected?: boolean;
  },
): Promise<PaperRecordSummary> {
  return apiRequest<PaperRecordSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/papers`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function updateProjectPaper(
  projectId: string,
  paperId: string,
  input: {
    user_selected?: boolean;
    status?:
      | "discovered"
      | "included"
      | "excluded"
      | "ambiguous"
      | "retracted_excluded"
      | "retracted_pinned";
    screening_reason?: string;
    retraction_override_reason?: string;
    selected_candidate_index?: number;
  },
): Promise<PaperRecordSummary> {
  return apiRequest<PaperRecordSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/papers/${encodeURIComponent(paperId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function acquireProjectPaper(
  projectId: string,
  paperId: string,
  input: { explicit_url?: string; run_id?: string } = {},
): Promise<AcquireResponse> {
  return apiRequest<AcquireResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/papers/${encodeURIComponent(paperId)}/acquire`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export async function uploadPaperPdf(
  projectId: string,
  paperId: string,
  file: File,
): Promise<SourceSummary> {
  if (!memoryCsrfToken) {
    throw new ApiProblemError({
      status: 403,
      code: "csrf_missing",
      detail: "Unlock your local session with the bootstrap token first.",
    });
  }
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(
    `/api/v1/projects/${encodeURIComponent(projectId)}/papers/${encodeURIComponent(paperId)}/upload-pdf`,
    {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "X-CSRF-Token": memoryCsrfToken,
      },
      body: form,
    },
  );
  if (!res.ok) {
    return parseErrorResponse(res);
  }
  return (await res.json()) as SourceSummary;
}

export async function fetchSourcePdfBytes(
  projectId: string,
  sourceId: string,
): Promise<ArrayBuffer> {
  const res = await fetch(
    `/api/v1/projects/${encodeURIComponent(projectId)}/sources/${encodeURIComponent(sourceId)}/pdf`,
    {
      credentials: "same-origin",
    },
  );
  if (!res.ok) {
    return parseErrorResponse(res);
  }
  return res.arrayBuffer();
}

export function fetchRetrievalStatus(projectId: string): Promise<RetrievalStatusResponse> {
  return apiRequest<RetrievalStatusResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/retrieval/status`,
  );
}

export function rebuildRetrievalIndex(
  projectId: string,
  input: { lane?: "literature" | "original_work"; use_docling?: boolean } = {},
): Promise<IndexRebuildResponse> {
  return apiRequest<IndexRebuildResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/retrieval/rebuild`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function searchProjectRetrieval(
  projectId: string,
  input: {
    query: string;
    lane?: "literature" | "original_work";
    mode?: "dense_only" | "lexical_only" | "hybrid" | "hybrid_rerank";
    top_k?: number;
    paper_id?: string;
    max_per_paper?: number;
    include_suspect?: boolean;
  },
): Promise<RetrievalSearchResponse> {
  return apiRequest<RetrievalSearchResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/retrieval/search`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function fetchChunkContext(
  projectId: string,
  chunkId: string,
  window = 1,
): Promise<ChunkContextResponse> {
  return apiRequest<ChunkContextResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/retrieval/chunks/${encodeURIComponent(chunkId)}/context?window=${window}`,
  );
}

export function fetchResearchInventory(projectId: string): Promise<ResearchInventoryResponse> {
  return apiRequest<ResearchInventoryResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/inventory`,
  );
}

export function runExperimentRecipe(
  projectId: string,
  input: {
    recipe_id:
      | "binary_detection_v1"
      | "descriptive_stats_v1"
      | "outlier_iqr_v1"
      | "compare_groups_v1";
    relative_csv_path: string;
    params?: Record<string, unknown>;
  },
): Promise<ExperimentRunResponse> {
  return apiRequest<ExperimentRunResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/experiments/run`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function fetchStagedClaims(projectId: string): Promise<{ items: StagedClaimSummary[] }> {
  return apiRequest<{ items: StagedClaimSummary[] }>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/claims`,
  );
}

export function stageProjectClaim(
  projectId: string,
  input: {
    text: string;
    kind: "literature" | "original" | "inference";
    evidence_ids?: string[];
    result_ids?: string[];
    uncertainty?: string;
  },
): Promise<StagedClaimSummary> {
  return apiRequest<StagedClaimSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/claims/stage`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function fetchContributions(projectId: string): Promise<{ items: ContributionSummary[] }> {
  return apiRequest<{ items: ContributionSummary[] }>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/contributions`,
  );
}

export function proposeContribution(
  projectId: string,
  input: {
    statement: string;
    kind: "implementation" | "empirical_observation" | "method" | "replication" | "evaluation";
    evidence_ids?: string[];
    result_ids?: string[];
    limitations: string[];
    confidence?: "high" | "moderate" | "low";
  },
): Promise<ContributionSummary> {
  return apiRequest<ContributionSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/contributions`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function decideContribution(
  projectId: string,
  contributionId: string,
  input: {
    decision: "approved" | "rejected";
    expected_target_hash: string;
    note?: string;
  },
): Promise<ContributionSummary> {
  return apiRequest<ContributionSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/contributions/${encodeURIComponent(contributionId)}/decide`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function fetchManuscriptOverview(projectId: string): Promise<ManuscriptOverviewResponse> {
  return apiRequest<ManuscriptOverviewResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/manuscript/sections`,
  );
}

export function fetchSectionDetail(
  projectId: string,
  sectionId: string,
): Promise<ManuscriptSectionDetailResponse> {
  return apiRequest<ManuscriptSectionDetailResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/manuscript/sections/${encodeURIComponent(sectionId)}`,
  );
}

export function saveManuscriptSection(
  projectId: string,
  sectionId: string,
  input: {
    section_kind:
      | "abstract"
      | "introduction"
      | "related_work"
      | "methodology"
      | "results"
      | "discussion"
      | "conclusion"
      | "limitations";
    title: string;
    is_synthetic: boolean;
    blocks: Record<string, unknown>[];
    expected_revision_id?: string | null;
    check_concurrency?: boolean;
  },
): Promise<ManuscriptSectionDetailResponse> {
  return apiRequest<ManuscriptSectionDetailResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/manuscript/sections/${encodeURIComponent(sectionId)}`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function generateManuscriptFigure(
  projectId: string,
  input: { result_ids?: string[] | null; title?: string },
): Promise<FigureGenerateResponse> {
  return apiRequest<FigureGenerateResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/manuscript/figures`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function fetchReviewOverview(projectId: string): Promise<ReviewOverviewResponse> {
  return apiRequest<ReviewOverviewResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/review/issues`,
  );
}

export function runManuscriptReview(projectId: string): Promise<ReviewOverviewResponse> {
  return apiRequest<ReviewOverviewResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/review/run`,
    { method: "POST" },
    true,
  );
}

export function decideReviewIssue(
  projectId: string,
  issueId: string,
  input: { status: "resolved" | "wont_fix"; resolution_note?: string },
): Promise<ReviewIssueSummary> {
  return apiRequest<ReviewIssueSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/review/issues/${encodeURIComponent(issueId)}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function decideFinalManuscriptApproval(
  projectId: string,
  input: {
    decision: "approved" | "rejected";
    expected_manuscript_hash: string;
    note?: string;
  },
): Promise<ApprovalRecord> {
  return apiRequest<ApprovalRecord>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/review/final-approval`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function exportManuscriptBundle(
  projectId: string,
  input: { title: string; mode: "draft" | "verified"; compile_pdf?: boolean },
): Promise<ExportBundleResponse> {
  return apiRequest<ExportBundleResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/export`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function fetchMemoryOverview(projectId: string): Promise<MemoryOverviewResponse> {
  return apiRequest<MemoryOverviewResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/overview`,
  );
}

export function fetchMemoryGraph(
  projectId: string,
  params?: { root_id?: string; max_hops?: number },
): Promise<GraphNeighborhoodResponse> {
  const sp = new URLSearchParams();
  if (params?.root_id) sp.set("root_id", params.root_id);
  if (params?.max_hops) sp.set("max_hops", String(params.max_hops));
  const qs = sp.toString() ? `?${sp.toString()}` : "";
  return apiRequest<GraphNeighborhoodResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/graph${qs}`,
  );
}

export function rebuildMemoryGraph(projectId: string): Promise<GraphStatusResponse> {
  return apiRequest<GraphStatusResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/rebuild`,
    { method: "POST" },
    true,
  );
}

export function recallProjectMemory(
  projectId: string,
  input: { target_section_id?: string | null; query?: string | null },
): Promise<MemoryContextSummary> {
  return apiRequest<MemoryContextSummary>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/recall`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function createMemorySnapshot(
  projectId: string,
  branchName = "main",
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/snapshots`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ branch_name: branchName }),
    },
    true,
  );
}

export function compareMemorySnapshots(
  projectId: string,
  oldSnapshotId: string,
  newSnapshotId: string,
): Promise<Record<string, unknown>> {
  const sp = new URLSearchParams({
    old_snapshot_id: oldSnapshotId,
    new_snapshot_id: newSnapshotId,
  });
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/snapshots/compare?${sp.toString()}`,
  );
}

export function submitRevisionPlanRequest(
  projectId: string,
  input: {
    base_snapshot_id: string;
    request_text: string;
    target_section_ids: string[];
    expected_main_head_id?: string | null;
  },
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/revisions/request`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function recordMemoryFeedback(
  projectId: string,
  input: {
    target_kind: "ManuscriptSnapshot" | "SectionRevision" | "ReviewIssue" | "Decision";
    target_id: string;
    category: string;
    decision: string;
    notes: string;
  },
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/feedback`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function proposeMemoryLesson(
  projectId: string,
  input: { task_family: string; category: string; lesson_text: string },
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/lessons`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function proposePolicyCandidate(
  projectId: string,
  config: Record<string, unknown>,
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/policies`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ config }),
    },
    true,
  );
}

export function evaluatePolicyCandidate(
  projectId: string,
  candidatePolicyId: string,
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/policies/evaluate`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ candidate_policy_id: candidatePolicyId }),
    },
    true,
  );
}

export function activatePolicyCandidate(
  projectId: string,
  input: { candidate_policy_id: string; expected_policy_hash: string; note?: string },
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/policies/activate`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function rollbackPolicyVersion(
  projectId: string,
  input: { target_policy_id: string; reason?: string },
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/policies/rollback`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function exportMemoryVault(projectId: string): Promise<ObsidianExportResponse> {
  return apiRequest<ObsidianExportResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/memory/vault/export`,
    { method: "POST" },
    true,
  );
}

export function fetchStyleOverview(projectId: string): Promise<StyleOverviewResponse> {
  return apiRequest<StyleOverviewResponse>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/style/overview`,
  );
}

export function verifyStyleExemplar(
  projectId: string,
  input: {
    paper_id: string;
    venue_name: string;
    publication_year?: number | null;
    track_label?: string;
    publication_type?: string;
    local_processing_allowed?: boolean;
  },
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/style/exemplars/verify`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function buildStyleProfile(
  projectId: string,
  input: { article_type?: string; allow_limited?: boolean } = {},
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/style/profiles/build`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function decideStyleProfile(
  projectId: string,
  profileVersionId: string,
  input: { decision: "approved" | "rejected"; expected_profile_hash: string; note?: string },
): Promise<ApprovalRecord> {
  return apiRequest<ApprovalRecord>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/style/profiles/${encodeURIComponent(profileVersionId)}/decide`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(input),
    },
    true,
  );
}

export function runOriginalityScreen(projectId: string): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/style/originality`,
    { method: "POST" },
    true,
  );
}

export function runPublicationStyleReview(
  projectId: string,
  profileVersionId?: string | null,
): Promise<Record<string, unknown>> {
  return apiRequest<Record<string, unknown>>(
    `/api/v1/projects/${encodeURIComponent(projectId)}/style/review`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ profile_version_id: profileVersionId ?? null }),
    },
    true,
  );
}
