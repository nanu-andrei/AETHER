"""Authoritative 20-stage and 5-auxiliary-skill registry with SKILL.md parity checks."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from aether.domain.errors import ConfigError
from aether.domain.schemas import AuxiliarySkillSpec, StageSpec
from aether.domain.statuses import ApprovalKind

_FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)


@dataclass(frozen=True)
class LoadedSkill:
    slug: str
    name: str
    description: str
    sha256: str
    path: Path
    content: str


STAGE_SPECS: tuple[StageSpec, ...] = (
    StageSpec(
        stage_id="STG-01",
        order=1,
        slug="workspace-init",
        mode="deterministic",
        skill_path="skills/workspace-init/SKILL.md",
        tool_names=("init_workspace", "validate_config", "register_artifact"),
        input_artifact_kinds=(),
        output_artifact_kind="WorkspaceManifest",
        output_schema_name="WorkspaceManifest",
        max_model_calls=0,
        max_tool_calls=10,
        allowed_next_stages=("STG-02",),
    ),
    StageSpec(
        stage_id="STG-02",
        order=2,
        slug="research-ingestion",
        mode="hybrid",
        skill_path="skills/research-ingestion/SKILL.md",
        tool_names=(
            "scan_research_directory",
            "read_source_code",
            "read_dataset",
            "read_experiment_logs",
        ),
        input_artifact_kinds=("WorkspaceManifest",),
        output_artifact_kind="ResearchInventory",
        output_schema_name="ResearchInventory",
        max_model_calls=4,
        max_tool_calls=20,
        allowed_next_stages=("STG-03",),
    ),
    StageSpec(
        stage_id="STG-03",
        order=3,
        slug="research-planning",
        mode="agent",
        skill_path="skills/research-planning/SKILL.md",
        tool_names=("read_research_inventory", "save_research_plan"),
        input_artifact_kinds=("ResearchInventory",),
        output_artifact_kind="ResearchPlan",
        output_schema_name="ResearchPlan",
        allowed_next_stages=("STG-04",),
    ),
    StageSpec(
        stage_id="STG-04",
        order=4,
        slug="search-strategy",
        mode="agent",
        skill_path="skills/search-strategy/SKILL.md",
        tool_names=("generate_search_queries", "read_search_log"),
        input_artifact_kinds=("ResearchPlan",),
        output_artifact_kind="SearchPlan",
        output_schema_name="SearchPlan",
        allowed_next_stages=("STG-05",),
    ),
    StageSpec(
        stage_id="STG-05",
        order=5,
        slug="paper-discovery",
        mode="hybrid",
        skill_path="skills/paper-discovery/SKILL.md",
        tool_names=(
            "search_openalex",
            "search_semantic_scholar",
            "search_arxiv",
            "search_crossref",
            "resolve_doi",
            "find_paper_by_title",
            "get_paper_references",
            "get_citing_papers",
            "search_papers",
            "resolve_paper",
        ),
        input_artifact_kinds=("SearchPlan",),
        output_artifact_kind="DiscoveryReport",
        output_schema_name="DiscoveryReport",
        allowed_next_stages=("STG-06",),
    ),
    StageSpec(
        stage_id="STG-06",
        order=6,
        slug="paper-screening",
        mode="hybrid",
        skill_path="skills/paper-screening/SKILL.md",
        tool_names=(
            "get_paper_metadata",
            "deduplicate_papers",
            "check_retraction_status",
            "save_screening_decision",
        ),
        input_artifact_kinds=("DiscoveryReport",),
        output_artifact_kind="ScreeningReport",
        output_schema_name="ScreeningReport",
        allowed_next_stages=("STG-07",),
    ),
    StageSpec(
        stage_id="STG-07",
        order=7,
        slug="paper-acquisition",
        mode="deterministic",
        skill_path="skills/paper-acquisition/SKILL.md",
        tool_names=(
            "find_open_access_pdf",
            "download_pdf",
            "download_html",
            "extract_pdf_links",
            "browser_search",
            "validate_pdf",
            "calculate_file_hash",
            "register_document",
            "acquire_paper",
        ),
        input_artifact_kinds=("ScreeningReport",),
        output_artifact_kind="AcquisitionManifest",
        output_schema_name="AcquisitionManifest",
        approval_gate=ApprovalKind.MISSING_SELECTED_PAPER_WAIVER,
        max_model_calls=0,
        allowed_next_stages=("STG-08",),
    ),
    StageSpec(
        stage_id="STG-08",
        order=8,
        slug="document-parsing",
        mode="deterministic",
        skill_path="skills/document-parsing/SKILL.md",
        tool_names=(
            "parse_pdf",
            "extract_sections",
            "extract_tables",
            "extract_figures",
            "extract_equations",
            "extract_references",
            "ocr_page",
            "validate_extraction",
            "parse_document",
        ),
        input_artifact_kinds=("AcquisitionManifest",),
        output_artifact_kind="ParsedDocument",
        output_schema_name="ParsedDocument",
        approval_gate=ApprovalKind.EXTRACTION_QUALITY,
        max_model_calls=0,
        allowed_next_stages=("STG-09",),
    ),
    StageSpec(
        stage_id="STG-09",
        order=9,
        slug="rag-indexing",
        mode="deterministic",
        skill_path="skills/rag-indexing/SKILL.md",
        tool_names=(
            "chunk_document",
            "generate_embeddings",
            "generate_sparse_vectors",
            "index_document",
            "validate_index",
        ),
        input_artifact_kinds=("ParsedDocument",),
        output_artifact_kind="IndexManifest",
        output_schema_name="IndexManifest",
        max_model_calls=0,
        allowed_next_stages=("STG-10",),
    ),
    StageSpec(
        stage_id="STG-10",
        order=10,
        slug="evidence-extraction",
        mode="hybrid",
        skill_path="skills/evidence-extraction/SKILL.md",
        tool_names=(
            "hybrid_search",
            "rerank_results",
            "retrieve_context",
            "get_source_page",
            "find_supporting_evidence",
            "find_conflicting_evidence",
            "register_claim",
            "semantic_search",
            "keyword_search",
        ),
        input_artifact_kinds=("IndexManifest", "ResearchPlan"),
        output_artifact_kind="EvidenceReport",
        output_schema_name="EvidenceReport",
        allowed_next_stages=("STG-11",),
    ),
    StageSpec(
        stage_id="STG-11",
        order=11,
        slug="literature-synthesis",
        mode="agent",
        skill_path="skills/literature-synthesis/SKILL.md",
        tool_names=("search_paper", "hybrid_search", "read_evidence", "save_literature_report"),
        input_artifact_kinds=("EvidenceReport", "ScreeningReport"),
        output_artifact_kind="LiteratureReport",
        output_schema_name="LiteratureReport",
        allowed_next_stages=("STG-12",),
    ),
    StageSpec(
        stage_id="STG-12",
        order=12,
        slug="experimental-analysis",
        mode="hybrid",
        skill_path="skills/experimental-analysis/SKILL.md",
        tool_names=(
            "read_dataset",
            "calculate_statistics",
            "calculate_metrics",
            "detect_outliers",
            "compare_experiments",
            "run_approved_analysis",
            "read_experiment_results",
        ),
        input_artifact_kinds=("ResearchInventory", "LiteratureReport"),
        output_artifact_kind="ExperimentReport",
        output_schema_name="ExperimentReport",
        approval_gate=ApprovalKind.ANALYSIS_PLAN,
        allowed_next_stages=("STG-13",),
    ),
    StageSpec(
        stage_id="STG-13",
        order=13,
        slug="novelty-analysis",
        mode="agent",
        skill_path="skills/novelty-analysis/SKILL.md",
        tool_names=(
            "search_original_work",
            "find_conflicting_evidence",
            "read_experiment_results",
            "read_evidence",
        ),
        input_artifact_kinds=("LiteratureReport", "ExperimentReport", "ResearchPlan"),
        output_artifact_kind="ContributionReport",
        output_schema_name="ContributionReport",
        approval_gate=ApprovalKind.CONTRIBUTION_STATEMENT,
        allowed_next_stages=("STG-14",),
    ),
    StageSpec(
        stage_id="STG-14",
        order=14,
        slug="paper-outlining",
        mode="agent",
        skill_path="skills/paper-outlining/SKILL.md",
        tool_names=("save_outline", "read_evidence", "read_experiment_results", "read_guidelines"),
        input_artifact_kinds=("ContributionReport", "LiteratureReport", "ExperimentReport"),
        output_artifact_kind="ManuscriptOutline",
        output_schema_name="ManuscriptOutline",
        allowed_next_stages=("STG-15",),
    ),
    StageSpec(
        stage_id="STG-15",
        order=15,
        slug="scientific-writing",
        mode="agent",
        skill_path="skills/scientific-writing/SKILL.md",
        tool_names=(
            "hybrid_search",
            "read_evidence",
            "read_experiment_results",
            "write_section",
            "read_section",
            "register_citation",
        ),
        input_artifact_kinds=("ManuscriptOutline", "EvidenceReport", "ExperimentReport"),
        output_artifact_kind="SectionDraft",
        output_schema_name="SectionDraft",
        allowed_next_stages=("STG-16",),
    ),
    StageSpec(
        stage_id="STG-16",
        order=16,
        slug="figure-generation",
        mode="deterministic",
        skill_path="skills/figure-generation/SKILL.md",
        tool_names=("generate_plot", "generate_table", "generate_bibtex", "read_experiment_results"),
        input_artifact_kinds=("ManuscriptOutline", "ExperimentReport", "SectionDraft"),
        output_artifact_kind="AssetManifest",
        output_schema_name="AssetManifest",
        max_model_calls=0,
        allowed_next_stages=("STG-17",),
    ),
    StageSpec(
        stage_id="STG-17",
        order=17,
        slug="peer-review",
        mode="agent",
        skill_path="skills/peer-review/SKILL.md",
        tool_names=(
            "read_section",
            "read_evidence",
            "read_experiment_results",
            "check_section_consistency",
            "record_review_issue",
        ),
        input_artifact_kinds=("SectionDraft", "AssetManifest", "ManuscriptOutline"),
        output_artifact_kind="ReviewReport",
        output_schema_name="ReviewReport",
        allowed_next_stages=("STG-18",),
    ),
    StageSpec(
        stage_id="STG-18",
        order=18,
        slug="citation-verification",
        mode="hybrid",
        skill_path="skills/citation-verification/SKILL.md",
        tool_names=(
            "verify_claim",
            "verify_reference",
            "verify_numerical_result",
            "check_unsupported_claims",
            "get_source_page",
        ),
        input_artifact_kinds=("SectionDraft", "ReviewReport", "EvidenceReport", "ExperimentReport"),
        output_artifact_kind="VerificationReport",
        output_schema_name="VerificationReport",
        allowed_next_stages=("STG-19",),
    ),
    StageSpec(
        stage_id="STG-19",
        order=19,
        slug="scientific-revision",
        mode="hybrid",
        skill_path="skills/scientific-revision/SKILL.md",
        tool_names=(
            "update_section",
            "find_supporting_evidence",
            "find_conflicting_evidence",
            "request_human_review",
        ),
        input_artifact_kinds=("ReviewReport", "VerificationReport", "SectionDraft"),
        output_artifact_kind="RevisionPlan",
        output_schema_name="RevisionPlan",
        approval_gate=ApprovalKind.FINAL_MANUSCRIPT,
        allowed_next_stages=("STG-04", "STG-12", "STG-15", "STG-16", "STG-20"),
    ),
    StageSpec(
        stage_id="STG-20",
        order=20,
        slug="paper-export",
        mode="deterministic",
        skill_path="skills/paper-export/SKILL.md",
        tool_names=("generate_bibtex", "generate_latex", "compile_pdf", "register_artifact"),
        input_artifact_kinds=("SectionDraft", "AssetManifest", "VerificationReport"),
        output_artifact_kind="ExportManifest",
        output_schema_name="ExportManifest",
        max_model_calls=0,
        allowed_next_stages=(),
    ),
)

AUXILIARY_SKILL_SPECS: tuple[AuxiliarySkillSpec, ...] = (
    AuxiliarySkillSpec(
        skill_id="AUX-01",
        slug="research-memory-recall",
        skill_path="skills/research-memory-recall/SKILL.md",
        tool_names=(
            "get_memory_context",
            "search_research_memory",
            "find_prior_revisions",
            "traverse_claim_lineage",
            "get_applicable_lessons",
            "find_recurring_issues",
        ),
        integration_points=(
            "STG-03",
            "STG-06",
            "STG-10",
            "STG-11",
            "STG-13",
            "STG-14",
            "STG-15",
            "STG-17",
            "STG-18",
            "STG-19",
        ),
    ),
    AuxiliarySkillSpec(
        skill_id="AUX-02",
        slug="revision-planning",
        skill_path="skills/revision-planning/SKILL.md",
        tool_names=(
            "get_memory_context",
            "get_revision_diff",
            "trace_revision_impact",
            "propose_revision_plan",
            "request_memory_review",
        ),
        integration_points=("STG-19",),
    ),
    AuxiliarySkillSpec(
        skill_id="AUX-03",
        slug="improvement-learning",
        skill_path="skills/improvement-learning/SKILL.md",
        tool_names=(
            "find_recurring_issues",
            "propose_lesson",
            "propose_policy_candidate",
            "compare_policy_evaluation",
            "request_memory_review",
        ),
        integration_points=("STG-20",),
    ),
    AuxiliarySkillSpec(
        skill_id="AUX-04",
        slug="publication-style-analysis",
        skill_path="skills/publication-style-analysis/SKILL.md",
        tool_names=(
            "search_ranked_exemplars",
            "verify_venue_rank",
            "verify_publication_track",
            "get_exemplar_metrics",
            "record_move_observation",
            "propose_style_profile",
            "get_writing_profile",
        ),
        integration_points=("STG-04", "STG-05", "STG-06", "STG-07", "STG-08", "STG-09", "STG-11"),
    ),
    AuxiliarySkillSpec(
        skill_id="AUX-05",
        slug="academic-style-review",
        skill_path="skills/academic-style-review/SKILL.md",
        tool_names=(
            "get_writing_profile",
            "get_section_style_patterns",
            "check_originality",
            "record_style_review",
        ),
        integration_points=("STG-14", "STG-15", "STG-17", "STG-18", "STG-19", "STG-20"),
    ),
)

STAGES_BY_ID: dict[str, StageSpec] = {s.stage_id: s for s in STAGE_SPECS}
STAGES_BY_SLUG: dict[str, StageSpec] = {s.slug: s for s in STAGE_SPECS}
AUX_SKILLS_BY_ID: dict[str, AuxiliarySkillSpec] = {a.skill_id: a for a in AUXILIARY_SKILL_SPECS}
AUX_SKILLS_BY_SLUG: dict[str, AuxiliarySkillSpec] = {a.slug: a for a in AUXILIARY_SKILL_SPECS}


def load_and_verify_skill(skill_root: Path, slug: str) -> LoadedSkill:
    """Load a trusted runtime SKILL.md, parse its YAML frontmatter, and hash its content."""
    if slug not in STAGES_BY_SLUG and slug not in AUX_SKILLS_BY_SLUG:
        raise ConfigError(f"Unknown runtime skill slug '{slug}'", code="unknown_skill_slug")
    skill_path = (skill_root / slug / "SKILL.md").resolve()
    if not skill_path.is_file():
        raise ConfigError(f"Missing runtime skill file for '{slug}'", code="missing_skill_file")

    content = skill_path.read_text(encoding="utf-8")
    match = _FRONTMATTER_RE.match(content)
    if not match:
        raise ConfigError(f"Skill '{slug}' missing YAML frontmatter", code="invalid_skill_frontmatter")
    parsed = yaml.safe_load(match.group(1))
    if not isinstance(parsed, dict):
        raise ConfigError(f"Skill '{slug}' frontmatter must be a YAML mapping", code="invalid_skill_frontmatter")
    name = str(parsed.get("name", "")).strip()
    description = str(parsed.get("description", "")).strip()
    if name != slug or not description:
        raise ConfigError(
            f"Skill '{slug}' frontmatter name/description invalid (got name={name!r})",
            code="invalid_skill_frontmatter",
        )
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return LoadedSkill(
        slug=slug,
        name=name,
        description=description,
        sha256=digest,
        path=skill_path,
        content=content,
    )


def load_all_runtime_skills(skill_root: Path) -> dict[str, LoadedSkill]:
    """Load and verify all 25 runtime skills (20 core stages + 5 auxiliary)."""
    loaded: dict[str, LoadedSkill] = {}
    for slug in list(STAGES_BY_SLUG.keys()) + list(AUX_SKILLS_BY_SLUG.keys()):
        loaded[slug] = load_and_verify_skill(skill_root, slug)
    return loaded
