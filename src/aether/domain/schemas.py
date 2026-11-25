"""Strict Pydantic v2 domain models shared across AETHER."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aether.domain.statuses import (
    ApprovalKind,
    CapabilityState,
    ClaimType,
    FreshnessStatus,
    ProviderConfigState,
    RunStatus,
    StageStatus,
)


class StrictRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Locator(StrictRecord):
    source_id: str
    source_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    page_index: int | None = Field(default=None, ge=0)
    printed_page: str | None = None
    section_path: tuple[str, ...] = ()
    bbox: tuple[float, float, float, float] | None = None
    coordinate_system: Literal["pdf-top-left", "docling-bottom-left"] | None = None
    block_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def check_span(self) -> Locator:
        if self.end <= self.start:
            raise ValueError("Invalid half-open span: end must be > start")
        return self


class EvidenceCandidate(StrictRecord):
    chunk_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    relation: Literal["supports", "contradicts", "context"]
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def check_span(self) -> EvidenceCandidate:
        if self.end <= self.start:
            raise ValueError("Invalid half-open span: end must be > start")
        return self


class EvidenceRecord(StrictRecord):
    evidence_id: str
    chunk_id: str
    locator: Locator
    exact_text: str = Field(min_length=1)
    relation: Literal["supports", "contradicts", "context"]
    status: Literal["span_verified", "needs_review", "rejected"]


class ClaimProposal(StrictRecord):
    text: str = Field(min_length=1, max_length=2500)
    kind: ClaimType
    evidence_ids: tuple[str, ...] = ()
    result_ids: tuple[str, ...] = ()
    uncertainty: str | None = None


class StageResult(StrictRecord):
    stage_id: str
    status: Literal["succeeded", "blocked", "failed", "needs_review", "retryable"]
    artifact_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    error_code: str | None = None


class DomainEvent(StrictRecord):
    seq: int = Field(ge=1)
    event_id: str
    project_id: str
    run_id: str
    type: str
    stage_id: str | None = None
    schema_version: int = Field(default=1, ge=1)
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    dedupe_key: str


class ProblemDetails(StrictRecord):
    type: str = "about:blank"
    title: str
    status: int = Field(ge=400, le=599)
    code: str
    detail: str
    request_id: str
    retryable: bool = False
    field_errors: dict[str, str] | None = None


class ToolSpec(StrictRecord):
    name: str
    family: Literal[
        "discovery",
        "acquisition",
        "parsing",
        "rag",
        "evidence",
        "experiments",
        "writing",
        "verification",
        "export",
        "memory",
        "style",
        "infra",
    ]
    description: str
    llm_visible: bool = True
    allowed_stages: tuple[str, ...]
    side_effect: Literal["read", "proposal", "approved_write", "internal_state"]
    timeout_seconds: float = Field(gt=0, le=600)
    max_calls_per_stage: int = Field(default=20, ge=1, le=200)
    max_response_chars: int = Field(default=32000, ge=256, le=200000)
    egress_policy: Literal["local_only", "metadata_query", "approved_excerpt"]
    retry_classification: Literal["never", "transient", "quota"]
    error_codes: tuple[str, ...] = ()
    input_schema_name: str
    output_schema_name: str


class StageSpec(StrictRecord):
    stage_id: str = Field(pattern=r"^STG-(0[1-9]|1[0-9]|20)$")
    order: int = Field(ge=1, le=20)
    slug: str
    mode: Literal["deterministic", "agent", "hybrid"]
    skill_path: str
    tool_names: tuple[str, ...]
    input_artifact_kinds: tuple[str, ...]
    output_artifact_kind: str
    output_schema_name: str
    approval_gate: ApprovalKind | None = None
    max_attempts: int = Field(default=3, ge=1, le=10)
    max_model_calls: int = Field(default=8, ge=0, le=30)
    max_tool_calls: int = Field(default=20, ge=0, le=100)
    allowed_next_stages: tuple[str, ...]


class AuxiliarySkillSpec(StrictRecord):
    skill_id: str = Field(pattern=r"^AUX-0[1-5]$")
    slug: str
    skill_path: str
    tool_names: tuple[str, ...]
    integration_points: tuple[str, ...]


class ArtifactRecord(StrictRecord):
    artifact_id: str
    kind: str
    relative_path: str
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    bytes: int = Field(ge=0)
    schema_version: int = Field(ge=1)
    producer_stage: str
    producer_attempt_id: str | None = None
    valid: bool = True
    created_at: datetime


class ApprovalRecord(StrictRecord):
    approval_id: str
    run_id: str
    kind: ApprovalKind
    target_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    status: Literal["pending", "approved", "rejected", "stale", "superseded"]
    decision: dict[str, Any] | None = None
    created_at: datetime
    decided_at: datetime | None = None


class RunSummary(StrictRecord):
    run_id: str
    thread_id: str
    project_id: str
    run_kind: Literal["initial", "revision"] = "initial"
    status: RunStatus
    freshness: FreshnessStatus = FreshnessStatus.FRESH
    active_stage: str | None = None
    config_hash: str
    workflow_version: str
    created_at: datetime
    updated_at: datetime
    error_code: str | None = None
    last_event_seq: int = Field(default=0, ge=0)


class ProjectSummary(StrictRecord):
    project_id: str
    slug: str
    display_name: str
    objective: str = ""
    language: str = "en"
    stage_status_summary: StageStatus | None = None
    latest_run: RunSummary | None = None
    created_at: datetime
    archived_at: datetime | None = None


class CapabilityEntry(StrictRecord):
    name: str
    state: CapabilityState
    version: str | None = None
    detail: str = ""
    required_for: tuple[str, ...] = ()


class HealthResponse(StrictRecord):
    status: Literal["ok", "degraded"]
    instance_id: str
    release_version: str
    api_contract_version: str
    db_status: Literal["ok", "error"]
    worker_status: Literal["online", "stale", "offline"]
    worker_heartbeat_age_seconds: float | None = None
    static_ui_ready: bool
    frontend_build_id: str | None = None


class CapabilitiesResponse(StrictRecord):
    instance_id: str
    release_version: str
    api_contract_version: str
    local_ready: bool
    research_run_eligible: bool
    provider_config_state: ProviderConfigState
    gemini_model: str | None = None
    gemini_key_present: bool
    allow_external_llm: bool
    last_verified_at: datetime | None = None
    last_verification_detail: str | None = None
    terms_notice: str
    capabilities: tuple[CapabilityEntry, ...]


class BootstrapRequest(StrictRecord):
    bootstrap_token: str | None = None


class BootstrapResponse(StrictRecord):
    csrf_token: str
    expires_at: datetime


class SessionStatusResponse(StrictRecord):
    authenticated: bool
    csrf_token: str | None = None
    expires_at: datetime | None = None


class StageAttemptSummary(StrictRecord):
    attempt_id: str
    run_id: str
    stage_id: str
    input_fingerprint: str
    attempt_no: int = Field(ge=1)
    status: StageStatus
    ui_status: str
    started_at: datetime
    ended_at: datetime | None = None
    output_manifest_id: str | None = None
    error: dict[str, Any] | None = None


class EvidenceSummary(StrictRecord):
    evidence_id: str
    chunk_id: str
    source_id: str
    source_hash: str
    start_offset: int
    end_offset: int
    exact_text: str
    relation: Literal["supports", "contradicts", "context"]
    locator: dict[str, Any]
    status: str


class ExperimentResultSummary(StrictRecord):
    result_id: str
    experiment_id: str
    recipe_id: str
    dataset_manifest_hash: str
    recipe_hash: str
    metric: str
    value: Any
    units: str
    uncertainty: dict[str, Any] | None = None
    limitations: list[str]
    created_at: datetime


class SectionSummary(StrictRecord):
    section_id: str
    kind: str
    current_revision_id: str | None = None
    display_order: int
    status: str
    content_hash: str | None = None
    author_kind: str | None = None
    markdown: str = ""
    claim_count: int = 0


class RunDetailResponse(StrictRecord):
    run: RunSummary
    stage_attempts: tuple[StageAttemptSummary, ...]
    approvals: tuple[ApprovalRecord, ...]
    evidence_count: int = Field(ge=0)
    experiment_result_count: int = Field(ge=0)
    section_count: int = Field(ge=0)
    recent_events: tuple[DomainEvent, ...] = ()


class SampleSetupResponse(StrictRecord):
    project_id: str
    label: str
    pdf_relative_path: str
    csv_relative_path: str
    pdf_sha256: str
    csv_sha256: str


class PaperLocationSummary(StrictRecord):
    location_id: str
    paper_id: str
    provider_id: str
    resolved_url: str
    url_type: Literal["pdf", "html", "doi", "local"]
    declared_license: str | None = None
    version_label: str | None = None
    access_status: str
    host: str
    checked_at: datetime


class PaperVersionSummary(StrictRecord):
    version_id: str
    paper_id: str
    provider_id: str
    version_type: str
    metadata_hash: str
    source_url: str | None = None
    retraction_status: str
    checked_at: datetime


class SourceSummary(StrictRecord):
    source_id: str
    paper_id: str | None = None
    version_id: str | None = None
    artifact_id: str
    source_type: str
    sha256: str
    access_status: str
    origin: str
    license: str | None = None
    relative_path: str
    bytes: int
    created_at: datetime


class PaperRecordSummary(StrictRecord):
    paper_id: str
    normalized_doi: str | None = None
    normalized_title: str
    display_title: str
    year: int | None = None
    authors: tuple[str, ...] = ()
    venue: str | None = None
    publication_type: str | None = None
    abstract: str | None = None
    status: str
    user_selected: bool = False
    retraction_status: str = "unknown"
    screening_reason: str | None = None
    retraction_override_reason: str | None = None
    ambiguity_candidates: tuple[dict[str, Any], ...] = ()
    versions: tuple[PaperVersionSummary, ...] = ()
    locations: tuple[PaperLocationSummary, ...] = ()
    sources: tuple[SourceSummary, ...] = ()
    updated_at: datetime | None = None


class PaperListResponse(StrictRecord):
    items: tuple[PaperRecordSummary, ...]
    total: int
    limit: int
    offset: int


class DiscoverResponse(StrictRecord):
    project_id: str
    discovered_count: int
    resolved_selected_count: int
    ambiguous_selected_count: int
    unresolved_selected_count: int
    warnings: tuple[str, ...] = ()
    items: tuple[PaperRecordSummary, ...] = ()


class AcquireResponse(StrictRecord):
    project_id: str
    paper_id: str
    status: str
    source: SourceSummary | None = None
    requires_waiver: bool = False
    approval_id: str | None = None
    detail: str = ""


class RetrievalHitSummary(StrictRecord):
    chunk_id: str
    source_id: str
    source_hash: str
    paper_id: str | None = None
    block_id: str
    block_start: int
    block_end: int
    page_index: int
    printed_page: str | None = None
    section_path: tuple[str, ...] = ()
    bbox: tuple[float, float, float, float] | None = None
    coordinate_system: str = "pdf-top-left"
    text: str
    dense_rank: int | None = None
    lexical_rank: int | None = None
    rrf_rank: int
    rerank_rank: int | None = None
    rerank_score: float | None = None
    eligible_for_evidence: bool
    element_kind: str = "prose"


class RetrievalSearchResponse(StrictRecord):
    project_id: str
    query: str
    generation_id: str
    collection_name: str
    source_type: str
    mode: str
    insufficient_evidence: bool
    latency_ms: float
    warnings: tuple[str, ...] = ()
    trace: dict[str, Any] = Field(default_factory=dict)
    hits: tuple[RetrievalHitSummary, ...] = ()


class CollectionStatusSummary(StrictRecord):
    collection_name: str
    active_generation_id: str | None = None
    model_revision: str
    reranker_revision: str
    dimension: int
    chunk_count: int
    eligible_chunk_count: int
    state: str


class RetrievalStatusResponse(StrictRecord):
    project_id: str
    collections: tuple[CollectionStatusSummary, ...] = ()


class IndexRebuildResponse(StrictRecord):
    project_id: str
    collection_name: str
    generation_id: str
    source_count: int
    chunk_count: int
    suspect_source_ids: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class ChunkContextResponse(StrictRecord):
    project_id: str
    chunk_id: str
    items: tuple[RetrievalHitSummary, ...] = ()


class CodeInventoryItem(StrictRecord):
    relative_path: str
    sha256: str
    bytes: int
    line_count: int
    functions: tuple[str, ...] = ()
    classes: tuple[str, ...] = ()
    imports: tuple[str, ...] = ()
    syntax_valid: bool = True


class DatasetColumnItem(StrictRecord):
    name: str
    dtype: str
    missing_count: int
    numeric_min: float | None = None
    numeric_max: float | None = None


class DatasetInventoryItem(StrictRecord):
    relative_path: str
    sha256: str
    bytes: int
    row_count: int
    columns: tuple[DatasetColumnItem, ...] = ()
    pii_flagged_columns: tuple[str, ...] = ()
    source_id: str | None = None


class ResearchInventoryResponse(StrictRecord):
    project_id: str
    code_files: tuple[CodeInventoryItem, ...] = ()
    datasets: tuple[DatasetInventoryItem, ...] = ()
    experiment_logs: tuple[str, ...] = ()
    sensitivity_flags: tuple[str, ...] = ()
    missing_metadata: tuple[str, ...] = ()


class ExperimentRunResponse(StrictRecord):
    project_id: str
    experiment_id: str
    recipe_id: str
    recipe_hash: str
    dataset_manifest_hash: str
    result_ids: tuple[str, ...]
    metrics: tuple[ExperimentResultSummary, ...] = ()
    raw_output: dict[str, Any] = Field(default_factory=dict)


class StagedClaimSummary(StrictRecord):
    claim_id: str
    text: str
    claim_type: str
    verification_state: str
    evidence_ids: tuple[str, ...] = ()
    result_ids: tuple[str, ...] = ()
    contradicting_evidence_ids: tuple[str, ...] = ()
    uncertainty: str | None = None
    rationale: str | None = None


class LiteratureMatrixEntry(StrictRecord):
    paper_id: str
    title: str
    doi: str | None = None
    year: int | None = None
    venue: str | None = None
    retraction_status: str
    supporting_evidence_ids: tuple[str, ...] = ()
    contradicting_evidence_ids: tuple[str, ...] = ()
    reported_findings: tuple[str, ...] = ()
    limitations_or_gaps: str


class ContributionSummary(StrictRecord):
    contribution_id: str
    statement: str
    kind: str
    evidence_ids: tuple[str, ...] = ()
    result_ids: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    confidence: str
    target_hash: str
    approval_id: str | None = None
    status: str


class SectionRevisionItem(StrictRecord):
    revision_id: str
    section_id: str
    parent_revision_id: str | None = None
    ast_artifact_id: str
    content_hash: str
    author_kind: str
    created_at: str


class ManuscriptSectionDetailResponse(StrictRecord):
    section_id: str
    section_kind: str
    display_order: int
    status: str
    revision_id: str
    parent_revision_id: str | None = None
    content_hash: str
    rendered_markdown: str
    diff_unified: str = ""
    diff_added_lines: int = 0
    diff_removed_lines: int = 0
    document: dict[str, Any]
    revisions: tuple[SectionRevisionItem, ...] = ()


class ManuscriptOverviewResponse(StrictRecord):
    project_id: str
    manuscript_hash: str
    sections: tuple[SectionSummary, ...] = ()
    figures: tuple[ArtifactRecord, ...] = ()
    verified_evidence: tuple[EvidenceSummary, ...] = ()
    experiment_results: tuple[ExperimentResultSummary, ...] = ()


class FigureGenerateResponse(StrictRecord):
    png_artifact_id: str
    svg_artifact_id: str
    png_relative_path: str
    svg_relative_path: str
    png_sha256: str
    svg_sha256: str
    title: str
    is_synthetic: bool
    result_ids: tuple[str, ...] = ()
    data_hash: str


class ReviewIssueSummary(StrictRecord):
    issue_id: str
    run_id: str
    section_revision_id: str
    claim_id: str | None = None
    severity: str
    category: str
    status: str
    details: dict[str, Any] = Field(default_factory=dict)


class ReviewOverviewResponse(StrictRecord):
    project_id: str
    manuscript_hash: str
    perspectives_evaluated: tuple[str, ...] = ()
    issues: tuple[ReviewIssueSummary, ...] = ()
    open_blocking_count: int = 0
    ready_for_final_approval: bool = False
    final_approval: ApprovalRecord | None = None


class ExportBundleResponse(StrictRecord):
    bundle_artifact_id: str
    mode: Literal["draft", "verified"]
    manuscript_hash: str
    compiler_status: str
    compiler_detail: str
    pdf_generated: bool
    is_synthetic: bool
    file_count: int
    files: tuple[str, ...] = ()
    bundle_sha256: str
    output_dir_relative: str


class GraphStatusResponse(StrictRecord):
    project_id: str
    generation_id: str
    backend_kind: Literal["ladybug", "sqlite_adjacency"]
    ladybug_native_loaded: bool
    highwater_seq: int
    node_count: int
    edge_count: int
    rebuilt: bool = False
    replayed_events: int = 0


class GraphNeighborhoodResponse(StrictRecord):
    project_id: str
    generation_id: str
    backend_kind: Literal["ladybug", "sqlite_adjacency"]
    nodes: list[dict[str, Any]] = Field(default_factory=list)
    edges: list[dict[str, Any]] = Field(default_factory=list)
    truncated: bool = False
    latency_ms: float = 0.0


class MemoryOverviewResponse(StrictRecord):
    project_id: str
    status: GraphStatusResponse
    snapshots: list[dict[str, Any]] = Field(default_factory=list)
    branches: list[dict[str, Any]] = Field(default_factory=list)
    revision_plans: list[dict[str, Any]] = Field(default_factory=list)
    policies: list[dict[str, Any]] = Field(default_factory=list)
    lessons: list[dict[str, Any]] = Field(default_factory=list)
    evaluations: list[dict[str, Any]] = Field(default_factory=list)
    feedback: list[dict[str, Any]] = Field(default_factory=list)


class ObsidianExportResponse(StrictRecord):
    project_id: str
    vault_root: str
    file_count: int
    preserved_user_notes_dir: str
    exported_at: str
    files: list[str] = Field(default_factory=list)


class StyleOverviewResponse(StrictRecord):
    project_id: str
    ranking_snapshot_id: str
    ranking_snapshot_sha256: str
    venues: list[dict[str, Any]] = Field(default_factory=list)
    exemplars: list[dict[str, Any]] = Field(default_factory=list)
    profiles: list[dict[str, Any]] = Field(default_factory=list)
    active_patterns: list[dict[str, Any]] = Field(default_factory=list)
    latest_originality: dict[str, Any] | None = None
    latest_style_review: dict[str, Any] | None = None




