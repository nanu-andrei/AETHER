"""Canonical typed ToolSpec registry covering all 12 AETHER tool families."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from aether.domain.schemas import ToolSpec
from aether.workflow.registry import AUXILIARY_SKILL_SPECS, STAGE_SPECS, load_all_runtime_skills

ToolFamily = Literal[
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
SideEffect = Literal["read", "proposal", "approved_write", "internal_state"]
EgressPolicy = Literal["local_only", "metadata_query", "approved_excerpt"]
RetryClass = Literal["never", "transient", "quota"]


def _spec(
    name: str,
    family: ToolFamily,
    description: str,
    allowed_stages: tuple[str, ...],
    *,
    llm_visible: bool = True,
    side_effect: SideEffect = "read",
    timeout_seconds: float = 30.0,
    egress_policy: EgressPolicy = "local_only",
    retry_classification: RetryClass = "never",
) -> ToolSpec:
    return ToolSpec(
        name=name,
        family=family,
        description=description,
        llm_visible=llm_visible,
        allowed_stages=allowed_stages,
        side_effect=side_effect,
        timeout_seconds=timeout_seconds,
        egress_policy=egress_policy,
        retry_classification=retry_classification,
        error_codes=("validation_error", "permission_denied", "tool_failed"),
        input_schema_name=f"{name}_args",
        output_schema_name=f"{name}_result",
    )


TOOL_SPECS: tuple[ToolSpec, ...] = (
    # --- TOOL-DISCOVERY ---
    _spec("generate_search_queries", "discovery", "Generate structured academic search queries.", ("search-strategy",), side_effect="proposal", egress_policy="metadata_query"),
    _spec("read_search_log", "discovery", "Read prior search log for deduplication.", ("search-strategy",), side_effect="read"),
    _spec("search_openalex", "discovery", "Search OpenAlex works endpoint.", ("paper-discovery",), egress_policy="metadata_query", retry_classification="transient"),
    _spec("search_semantic_scholar", "discovery", "Search Semantic Scholar Graph API.", ("paper-discovery",), egress_policy="metadata_query", retry_classification="transient"),
    _spec("search_arxiv", "discovery", "Search arXiv metadata API.", ("paper-discovery",), egress_policy="metadata_query", retry_classification="transient"),
    _spec("search_crossref", "discovery", "Query Crossref bibliographic API.", ("paper-discovery",), egress_policy="metadata_query", retry_classification="transient"),
    _spec("resolve_doi", "discovery", "Resolve a canonical DOI across authorized registries.", ("paper-discovery",), egress_policy="metadata_query", retry_classification="transient"),
    _spec("find_paper_by_title", "discovery", "Match an explicit paper title conservatively.", ("paper-discovery",), egress_policy="metadata_query", retry_classification="transient"),
    _spec("get_paper_references", "discovery", "Fetch one-hop paper references.", ("paper-discovery",), egress_policy="metadata_query", retry_classification="transient"),
    _spec("get_citing_papers", "discovery", "Fetch one-hop citing papers.", ("paper-discovery",), egress_policy="metadata_query", retry_classification="transient"),
    _spec("get_paper_metadata", "discovery", "Read normalized metadata for a candidate paper.", ("paper-screening",)),
    _spec("deduplicate_papers", "discovery", "Deduplicate candidate papers by DOI and metadata.", ("paper-screening",), llm_visible=False, side_effect="internal_state"),
    _spec("check_retraction_status", "discovery", "Check best-effort retraction/correction flags.", ("paper-screening",), egress_policy="metadata_query", retry_classification="transient"),
    _spec("save_screening_decision", "discovery", "Propose inclusion or exclusion decision for a paper.", ("paper-screening",), side_effect="proposal"),
    _spec("search_papers", "discovery", "Unified academic paper search facade.", ("paper-discovery",), egress_policy="metadata_query", retry_classification="transient"),
    _spec("resolve_paper", "discovery", "Resolve an explicit DOI/title/URL/local paper record.", ("paper-discovery",), egress_policy="metadata_query", retry_classification="transient"),

    # --- TOOL-ACQUISITION ---
    _spec("find_open_access_pdf", "acquisition", "Locate verified OA PDF link for an approved paper.", ("paper-acquisition",), llm_visible=False, egress_policy="metadata_query", retry_classification="transient"),
    _spec("download_pdf", "acquisition", "Download PDF from a registered candidate location safely.", ("paper-acquisition",), llm_visible=False, side_effect="approved_write", timeout_seconds=60.0, egress_policy="metadata_query", retry_classification="transient"),
    _spec("download_html", "acquisition", "Download public HTML landing page safely.", ("paper-acquisition",), llm_visible=False, side_effect="approved_write", egress_policy="metadata_query", retry_classification="transient"),
    _spec("extract_pdf_links", "acquisition", "Extract candidate OA PDF links from HTML.", ("paper-acquisition",), llm_visible=False),
    _spec("browser_search", "acquisition", "Optional guarded public page retrieval fallback.", ("paper-acquisition",), llm_visible=False, timeout_seconds=60.0, egress_policy="metadata_query"),
    _spec("validate_pdf", "acquisition", "Verify PDF header, page count, and identity.", ("paper-acquisition",), llm_visible=False),
    _spec("calculate_file_hash", "acquisition", "Compute SHA-256 hash of acquired source bytes.", ("paper-acquisition",), llm_visible=False),
    _spec("register_document", "acquisition", "Register immutable source artifact and metadata.", ("paper-acquisition",), llm_visible=False, side_effect="approved_write"),
    _spec("acquire_paper", "acquisition", "Acquire authorized full-text for an approved paper.", ("paper-acquisition",), llm_visible=False, side_effect="approved_write", timeout_seconds=60.0),

    # --- TOOL-PARSING ---
    _spec("parse_pdf", "parsing", "Parse PDF layout and text with Docling/PyMuPDF.", ("document-parsing",), llm_visible=False, side_effect="approved_write", timeout_seconds=180.0),
    _spec("extract_sections", "parsing", "Extract section hierarchy with offsets.", ("document-parsing",), llm_visible=False),
    _spec("extract_tables", "parsing", "Extract structured tables with page anchors.", ("document-parsing",), llm_visible=False),
    _spec("extract_figures", "parsing", "Extract figure captions and page references.", ("document-parsing",), llm_visible=False),
    _spec("extract_equations", "parsing", "Extract equations with page anchors.", ("document-parsing",), llm_visible=False),
    _spec("extract_references", "parsing", "Extract bibliography entries from parsed PDF.", ("document-parsing",), llm_visible=False),
    _spec("ocr_page", "parsing", "Run bounded OCR on scanned pages only.", ("document-parsing",), llm_visible=False, timeout_seconds=60.0),
    _spec("validate_extraction", "parsing", "Score extraction quality and flag unreliable pages.", ("document-parsing",), llm_visible=False),
    _spec("parse_document", "parsing", "Unified deterministic document parsing entrypoint.", ("document-parsing",), llm_visible=False, side_effect="approved_write", timeout_seconds=180.0),

    # --- TOOL-RAG ---
    _spec("chunk_document", "rag", "Create section- and page-aware chunks with offsets.", ("rag-indexing",), llm_visible=False, side_effect="approved_write"),
    _spec("generate_embeddings", "rag", "Generate bounded BGE-M3 dense embeddings.", ("rag-indexing",), llm_visible=False, timeout_seconds=120.0),
    _spec("generate_sparse_vectors", "rag", "Generate lexical/FTS tokens or sparse vectors.", ("rag-indexing",), llm_visible=False),
    _spec("index_document", "rag", "Insert chunks into staging generation in Qdrant and FTS5.", ("rag-indexing",), llm_visible=False, side_effect="approved_write"),
    _spec("validate_index", "rag", "Validate counts, finite vectors, and atomic activation.", ("rag-indexing",), llm_visible=False),
    _spec("hybrid_search", "rag", "Search current project factual index with dense+sparse RRF.", ("evidence-extraction", "literature-synthesis", "scientific-writing")),
    _spec("rerank_results", "rag", "Rerank retrieved passages with local cross-encoder.", ("evidence-extraction",)),
    _spec("retrieve_context", "rag", "Expand parent section context around a chunk.", ("evidence-extraction",)),
    _spec("semantic_search", "rag", "Diagnostic dense vector search.", ("evidence-extraction",)),
    _spec("keyword_search", "rag", "Diagnostic SQLite FTS5 lexical search.", ("evidence-extraction",)),
    _spec("search_paper", "rag", "Search chunks restricted to one source paper.", ("literature-synthesis",)),

    # --- TOOL-EVIDENCE ---
    _spec("get_source_page", "evidence", "Fetch canonical source page text and metadata.", ("evidence-extraction", "citation-verification")),
    _spec("find_supporting_evidence", "evidence", "Retrieve candidate supporting passages.", ("evidence-extraction", "scientific-revision")),
    _spec("find_conflicting_evidence", "evidence", "Retrieve candidate contradicting passages and limitations.", ("evidence-extraction", "novelty-analysis", "scientific-revision")),
    _spec("register_claim", "evidence", "Stage an atomic claim candidate linked to evidence/result IDs.", ("evidence-extraction",), side_effect="proposal"),
    _spec("read_evidence", "evidence", "Read verified evidence records in current project.", ("literature-synthesis", "novelty-analysis", "paper-outlining", "scientific-writing", "peer-review")),
    _spec("save_literature_report", "evidence", "Propose structured literature comparison matrix report.", ("literature-synthesis",), side_effect="proposal"),
    _spec("search_original_work", "evidence", "Search project original work inventory and code summaries.", ("novelty-analysis",)),

    # --- TOOL-EXPERIMENTS ---
    _spec("scan_research_directory", "experiments", "Inventory read-only original research directory.", ("research-ingestion",), llm_visible=False),
    _spec("read_source_code", "experiments", "Read original source code text/AST without executing.", ("research-ingestion",)),
    _spec("read_dataset", "experiments", "Read dataset schema, summary, and validated rows.", ("research-ingestion", "experimental-analysis")),
    _spec("read_experiment_logs", "experiments", "Read supplied experiment log files.", ("research-ingestion",)),
    _spec("read_research_inventory", "experiments", "Read canonical original research inventory.", ("research-planning",)),
    _spec("calculate_statistics", "experiments", "Run deterministic descriptive/inferential statistics recipe.", ("experimental-analysis",), llm_visible=False),
    _spec("calculate_metrics", "experiments", "Run deterministic evaluation metrics recipe.", ("experimental-analysis",), llm_visible=False),
    _spec("detect_outliers", "experiments", "Run deterministic outlier detection recipe.", ("experimental-analysis",), llm_visible=False),
    _spec("compare_experiments", "experiments", "Compare registered experiments on matching units/splits.", ("experimental-analysis",)),
    _spec("run_approved_analysis", "experiments", "Execute a whitelisted deterministic analysis recipe by ID.", ("experimental-analysis",), side_effect="approved_write", timeout_seconds=120.0),
    _spec("read_experiment_results", "experiments", "Read registered experimental results and limitations.", ("experimental-analysis", "novelty-analysis", "paper-outlining", "scientific-writing", "figure-generation", "peer-review")),

    # --- TOOL-WRITING ---
    _spec("read_guidelines", "writing", "Read venue/template formatting and structural guidelines.", ("paper-outlining",)),
    _spec("save_outline", "writing", "Propose structured manuscript outline and consistency record.", ("paper-outlining",), side_effect="proposal"),
    _spec("write_section", "writing", "Stage a structured section draft linked to claim/result IDs.", ("scientific-writing",), side_effect="proposal"),
    _spec("read_section", "writing", "Read current section revision AST and metadata.", ("scientific-writing", "peer-review")),
    _spec("update_section", "writing", "Propose targeted revision edits to an existing section.", ("scientific-revision",), side_effect="proposal"),
    _spec("register_citation", "writing", "Propose citation mapping between claim and verified paper.", ("scientific-writing",), side_effect="proposal"),
    _spec("generate_plot", "writing", "Deterministically render Matplotlib plot from registered results.", ("figure-generation",), llm_visible=False, side_effect="approved_write"),
    _spec("generate_table", "writing", "Deterministically render publication table from registered results.", ("figure-generation",), llm_visible=False, side_effect="approved_write"),

    # --- TOOL-VERIFICATION ---
    _spec("check_section_consistency", "verification", "Check symbol, unit, metric, and term consistency.", ("peer-review",)),
    _spec("record_review_issue", "verification", "Propose a structured review finding on a section/claim.", ("peer-review",), side_effect="proposal"),
    _spec("verify_claim", "verification", "Verify exact claim support against cited evidence/results.", ("citation-verification",)),
    _spec("verify_reference", "verification", "Verify citation metadata identity and bibliography match.", ("citation-verification",)),
    _spec("verify_numerical_result", "verification", "Verify manuscript number/unit against registered experiment result.", ("citation-verification",), llm_visible=False),
    _spec("check_unsupported_claims", "verification", "Scan section blocks for unlinked factual claims.", ("citation-verification",), llm_visible=False),

    # --- TOOL-EXPORT ---
    _spec("generate_bibtex", "export", "Render verified BibTeX from canonical citation registry.", ("figure-generation", "paper-export"), llm_visible=False, side_effect="approved_write"),
    _spec("generate_latex", "export", "Render LaTeX and Markdown manuscript bundle from AST.", ("paper-export",), llm_visible=False, side_effect="approved_write"),
    _spec("compile_pdf", "export", "Compile LaTeX with local TeX compiler (no shell escape).", ("paper-export",), llm_visible=False, side_effect="approved_write", timeout_seconds=120.0),

    # --- TOOL-MEMORY ---
    _spec("get_memory_context", "memory", "Hydrate canonical memory context for current snapshot/stage.", ("research-memory-recall", "revision-planning")),
    _spec("search_research_memory", "memory", "Search canonical and graph-linked project memories.", ("research-memory-recall",)),
    _spec("find_prior_revisions", "memory", "Retrieve prior manuscript snapshots and revision diffs.", ("research-memory-recall",)),
    _spec("traverse_claim_lineage", "memory", "Traverse claim->evidence->source lineage via fixed Cypher templates.", ("research-memory-recall",)),
    _spec("get_applicable_lessons", "memory", "Fetch active, non-expired, approved lessons for current task.", ("research-memory-recall",)),
    _spec("find_recurring_issues", "memory", "Find recurring unresolved or historical review issues.", ("research-memory-recall", "improvement-learning")),
    _spec("get_revision_diff", "memory", "Compute or read exact diff between two manuscript snapshots.", ("revision-planning",)),
    _spec("trace_revision_impact", "memory", "Compute server-side dependency closure for a requested change.", ("revision-planning",), llm_visible=False),
    _spec("propose_revision_plan", "memory", "Propose bounded RevisionPlan with impacted sections/claims.", ("revision-planning",), side_effect="proposal"),
    _spec("propose_lesson", "memory", "Propose scoped, non-active lesson candidate with provenance.", ("improvement-learning",), side_effect="proposal"),
    _spec("propose_policy_candidate", "memory", "Propose immutable PolicyVersion candidate without activation.", ("improvement-learning",), side_effect="proposal"),
    _spec("compare_policy_evaluation", "memory", "Run or inspect frozen holdout baseline vs candidate metrics.", ("improvement-learning",), llm_visible=False),
    _spec("request_memory_review", "memory", "Propose human approval request for revision/policy/lesson.", ("revision-planning", "improvement-learning"), side_effect="proposal"),

    # --- TOOL-STYLE ---
    _spec("search_ranked_exemplars", "style", "Search eligible B/A/A* published full-paper exemplars.", ("publication-style-analysis",)),
    _spec("verify_venue_rank", "style", "Verify conference rank against versioned ICORE/CORE snapshot.", ("publication-style-analysis",), llm_visible=False),
    _spec("verify_publication_track", "style", "Verify peer-reviewed full-paper track identity.", ("publication-style-analysis",), llm_visible=False),
    _spec("get_exemplar_metrics", "style", "Read locally computed structural metrics for an exemplar.", ("publication-style-analysis",)),
    _spec("record_move_observation", "style", "Stage a paragraph-level rhetorical move observation.", ("publication-style-analysis",), side_effect="proposal"),
    _spec("propose_style_profile", "style", "Propose versioned abstracted WritingProfile for approval.", ("publication-style-analysis",), side_effect="proposal"),
    _spec("get_writing_profile", "style", "Read approved abstracted WritingProfile and calibration state.", ("publication-style-analysis", "academic-style-review")),
    _spec("get_section_style_patterns", "style", "Retrieve abstracted rhetorical patterns for a section role.", ("academic-style-review",)),
    _spec("check_originality", "style", "Run n-gram/lexical overlap check against style corpus.", ("academic-style-review",), llm_visible=False),
    _spec("record_style_review", "style", "Record style rubric and originality findings for section.", ("academic-style-review",), side_effect="proposal"),

    # --- TOOL-INFRA ---
    _spec("init_workspace", "infra", "Initialize isolated project directories and SQLite DBs.", ("workspace-init",), llm_visible=False, side_effect="internal_state"),
    _spec("validate_config", "infra", "Validate project.yaml and non-secret capability flags.", ("workspace-init",), llm_visible=False, side_effect="internal_state"),
    _spec("save_research_plan", "infra", "Propose structured ResearchPlan artifact.", ("research-planning",), side_effect="proposal"),
    _spec("register_artifact", "infra", "Register content-addressed artifact in project manifest.", ("workspace-init", "paper-export"), llm_visible=False, side_effect="internal_state"),
    _spec("save_checkpoint", "infra", "Internal LangGraph checkpoint persistence.", (), llm_visible=False, side_effect="internal_state"),
    _spec("load_checkpoint", "infra", "Internal LangGraph checkpoint restore.", (), llm_visible=False, side_effect="internal_state"),
    _spec("get_pipeline_status", "infra", "Read current run and stage statuses.", (), llm_visible=False, side_effect="internal_state"),
    _spec("validate_output", "infra", "Validate candidate stage output against strict Pydantic contract.", (), llm_visible=False, side_effect="internal_state"),
    _spec("record_error", "infra", "Persist classified error event and attempt failure.", (), llm_visible=False, side_effect="internal_state"),
    _spec("request_human_review", "infra", "Propose a human review gate reason for LangGraph interrupt.", ("scientific-revision",), side_effect="proposal"),
)

TOOLS_BY_NAME: dict[str, ToolSpec] = {t.name: t for t in TOOL_SPECS}


def verify_registry_parity(skill_root: Path) -> dict[str, object]:
    """Verify exact parity across skills/, STAGE_SPECS, AUXILIARY_SKILL_SPECS, and TOOL_SPECS."""
    loaded_skills = load_all_runtime_skills(skill_root)
    errors: list[str] = []

    if len(TOOLS_BY_NAME) != len(TOOL_SPECS):
        errors.append("Duplicate tool names found in TOOL_SPECS")

    for stage in STAGE_SPECS:
        if stage.slug not in loaded_skills:
            errors.append(f"Missing skill file for stage {stage.stage_id} ({stage.slug})")
        for tool_name in stage.tool_names:
            spec = TOOLS_BY_NAME.get(tool_name)
            if spec is None:
                errors.append(f"Stage {stage.stage_id} references unregistered tool '{tool_name}'")
            elif stage.slug not in spec.allowed_stages:
                errors.append(f"Tool '{tool_name}' missing stage '{stage.slug}' in allowed_stages")

    for aux in AUXILIARY_SKILL_SPECS:
        if aux.slug not in loaded_skills:
            errors.append(f"Missing skill file for auxiliary skill {aux.skill_id} ({aux.slug})")
        for tool_name in aux.tool_names:
            spec = TOOLS_BY_NAME.get(tool_name)
            if spec is None:
                errors.append(f"Aux skill {aux.skill_id} references unregistered tool '{tool_name}'")
            elif aux.slug not in spec.allowed_stages:
                errors.append(f"Tool '{tool_name}' missing aux slug '{aux.slug}' in allowed_stages")

    for infra_hidden in ("save_checkpoint", "load_checkpoint", "init_workspace", "validate_config", "validate_output", "record_error"):
        spec = TOOLS_BY_NAME.get(infra_hidden)
        if spec is None or spec.llm_visible:
            errors.append(f"Internal tool '{infra_hidden}' must exist with llm_visible=False")

    if errors:
        raise AssertionError("Registry parity check failed:\n- " + "\n- ".join(errors))

    return {
        "stages": len(STAGE_SPECS),
        "auxiliary_skills": len(AUXILIARY_SKILL_SPECS),
        "loaded_skills": len(loaded_skills),
        "tools": len(TOOL_SPECS),
        "llm_visible_tools": sum(1 for t in TOOL_SPECS if t.llm_visible),
        "internal_tools": sum(1 for t in TOOL_SPECS if not t.llm_visible),
    }
