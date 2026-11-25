"""Complete 20-stage (STG-01..STG-20) durable LangGraph research & manuscript pipeline."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, Field

from aether.academic.pipeline import AcademicPipeline
from aether.config.project_config import ProjectConfig, load_project_config
from aether.config.settings import Settings
from aether.domain.errors import QuotaExhaustedError, ValidationError
from aether.domain.ids import new_uuid, sha256_bytes, sha256_json, utc_now
from aether.domain.schemas import ArtifactRecord, ClaimProposal, EvidenceCandidate, EvidenceRecord
from aether.domain.statuses import ApprovalKind, ClaimType, RunStatus
from aether.evidence.spans import validate_span
from aether.evidence.verification import (
    build_literature_comparison_matrix,
    propose_contribution_statement,
    verify_and_stage_claim,
)
from aether.experiments.ingestion import scan_research_inventory
from aether.experiments.recipes.binary_detection import RECIPE_ID as BINARY_RECIPE_ID
from aether.experiments.recipes.compare_groups import RECIPE_ID as COMPARE_RECIPE_ID
from aether.experiments.recipes.descriptive_stats import RECIPE_ID as DESC_RECIPE_ID
from aether.experiments.recipes.outlier_detection import RECIPE_ID as OUTLIER_RECIPE_ID
from aether.experiments.runner import run_whitelisted_recipe
from aether.llm.gateway import GatewayModelAdapter, ModelGateway
from aether.manuscript.authoring import load_section_ast_by_path, save_section_document
from aether.manuscript.bibtex import build_verified_bibtex
from aether.manuscript.export import export_manuscript_bundle
from aether.manuscript.figures import generate_metrics_figure
from aether.manuscript.review import evaluate_manuscript_findings, run_six_perspective_review
from aether.manuscript.schema import (
    CitationRun,
    FigureRefBlock,
    Heading,
    LimitationBlock,
    Paragraph,
    ResultRun,
    SectionBlock,
    SectionDocument,
    TableRefBlock,
    TextRun,
)
from aether.memory.projection import reconcile_outbox
from aether.memory.recall import recall_memory_context
from aether.memory.revisions import create_manuscript_snapshot
from aether.memory.vault import export_obsidian_vault
from aether.parsing.pipeline import PARSER_VERSION, ParsedBlock, ParsedDocument, parse_pdf_source
from aether.retrieval.chunker import CHUNKER_VERSION, ChunkRecord, chunk_parsed_document
from aether.retrieval.service import LITERATURE_COLLECTION, ORIGINAL_COLLECTION, RetrievalService
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.paths import ensure_project_tree, safe_resolve_under
from aether.storage.repositories import ProjectRepository
from aether.workflow.runtime_helpers import (
    ResearchGraphState,
    VerticalSliceDeps,
    find_best_sentence_span,
    load_skill_hash,
    read_artifact_json,
    run_idempotent_stage,
)
from aether.writing_style.originality import run_originality_check
from aether.writing_style.review import run_style_review

logger = logging.getLogger(__name__)
FULL_WORKFLOW_VERSION = "aether-full-20stage-1.0"


class FullPlanProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    research_questions: list[str] = Field(min_length=1, max_length=5)
    search_queries: list[str] = Field(min_length=1, max_length=6)
    methodology_summary: str = Field(min_length=10, max_length=1200)


class SectionNarrativeDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    introduction_lead: str = Field(min_length=20, max_length=1500)
    related_work_lead: str = Field(min_length=20, max_length=1500)
    methodology_lead: str = Field(min_length=20, max_length=1500)
    discussion_lead: str = Field(min_length=20, max_length=1500)
    conclusion_lead: str = Field(min_length=20, max_length=1500)


def compile_full_paper_graph(deps: VerticalSliceDeps, saver: SqliteSaver) -> Any:
    """Compile the complete 20-stage (STG-01..STG-20) durable LangGraph research & manuscript pipeline."""
    blobs_root = deps.project_root / "sources" / "blobs"

    def stage(
        stage_id: str,
        artifact_kind: str,
        state: ResearchGraphState,
        inputs: dict[str, Any],
        fn: Any,
    ) -> dict[str, Any]:
        return run_idempotent_stage(
            deps,
            state,
            stage_id=stage_id,
            workflow_version=FULL_WORKFLOW_VERSION,
            artifact_kind=artifact_kind,
            inputs_for_fingerprint=inputs,
            fn=fn,
        )

    def stg01_workspace(state: ResearchGraphState) -> dict[str, Any]:
        proj_cfg: ProjectConfig = load_project_config(deps.project_root / "project.yaml")

        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            mem = recall_memory_context(project_root=deps.project_root, repo=deps.repo, run_id=deps.run_id)
            return (
                {
                    "project_id": deps.project_id,
                    "slug": proj_cfg.project.id,
                    "objective": proj_cfg.research.objective,
                    "config_hash": proj_cfg.config_hash(),
                    "memory_generation_id": mem.graph_generation_id,
                    "memory_projected_through": mem.projected_through,
                    "memory_backend": mem.backend_kind,
                },
                [],
                {},
            )

        return stage("STG-01", "WorkspaceManifest", state, {"config_hash": proj_cfg.config_hash()}, _work)

    def stg02_ingestion(state: ResearchGraphState) -> dict[str, Any]:
        orig_dir = safe_resolve_under(deps.project_root, "original_work")
        files = sorted(p for p in orig_dir.rglob("*") if p.is_file() and not p.is_symlink())
        hashes = [sha256_bytes(p.read_bytes()) for p in files]

        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            inv = scan_research_inventory(
                project_id=deps.project_id,
                project_root=deps.project_root,
                repo=deps.repo,
                register_sources=True,
            )
            return inv.model_dump(mode="json"), [state["artifact_ids"]["STG-01"]], {}

        return stage(
            "STG-02",
            "ResearchInventory",
            state,
            {"st1": state["artifact_ids"]["STG-01"], "file_hashes": hashes},
            _work,
        )

    def stg03_planning(state: ResearchGraphState) -> dict[str, Any]:
        proj_cfg = load_project_config(deps.project_root / "project.yaml")
        inv = read_artifact_json(deps.project_root, deps.repo, state["artifact_ids"]["STG-02"])

        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            ds_names = [str(d.get("relative_path", "")) for d in inv.get("datasets", [])]
            plan_payload: dict[str, Any] = {
                "objective": proj_cfg.research.objective,
                "research_questions": [
                    f"What empirical performance and failure boundaries govern: {proj_cfg.research.objective}?",
                    "Which literature findings support or contradict observed calibration behavior?",
                ],
                "planned_datasets": ds_names,
                "planned_recipes": [BINARY_RECIPE_ID, DESC_RECIPE_ID, OUTLIER_RECIPE_ID, COMPARE_RECIPE_ID],
                "model_assisted": False,
            }
            if deps.provider_adapter is not None or (deps.settings.allow_external_llm and deps.settings.has_gemini_key()):
                gw = ModelGateway(
                    settings=deps.settings,
                    project_repo=deps.repo,
                    blobs_root=blobs_root,
                    provider_adapter=deps.provider_adapter,
                )
                try:
                    gw_res = gw.invoke_structured(
                        stage_id="STG-03",
                        prompt=(
                            "Produce concise research questions, search queries, and a grounded methodology summary "
                            f"for objective: {proj_cfg.research.objective}. Datasets: {ds_names}."
                        ),
                        schema=FullPlanProposal,
                        skill_hash=load_skill_hash(deps.skills_root, "STG-03"),
                        input_hash=sha256_json({"obj": proj_cfg.research.objective, "ds": ds_names}),
                        is_cancelled=deps.is_cancelled,
                    )
                    prop = FullPlanProposal.model_validate(gw_res.output)
                    plan_payload["research_questions"] = prop.research_questions
                    plan_payload["suggested_queries"] = prop.search_queries
                    plan_payload["methodology_summary"] = prop.methodology_summary
                    plan_payload["model_assisted"] = True
                except QuotaExhaustedError:
                    raise
                except Exception as exc:
                    logger.warning("STG-03 LLM planning fallback to deterministic plan: %s", type(exc).__name__)
            return plan_payload, [state["artifact_ids"]["STG-02"]], {}

        return stage(
            "STG-03",
            "ResearchPlan",
            state,
            {"st2": state["artifact_ids"]["STG-02"], "obj": proj_cfg.research.objective},
            _work,
        )

    def stg04_search_strategy(state: ResearchGraphState) -> dict[str, Any]:
        proj_cfg = load_project_config(deps.project_root / "project.yaml")
        plan = read_artifact_json(deps.project_root, deps.repo, state["artifact_ids"]["STG-03"])

        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            queries = list(plan.get("suggested_queries") or []) or [proj_cfg.research.objective[:160]]
            for sp in proj_cfg.research.selected_papers:
                if sp.title and sp.title not in queries:
                    queries.append(sp.title)
            return (
                {
                    "queries": queries[:6],
                    "selected_paper_count": len(proj_cfg.research.selected_papers),
                    "providers": ["openalex", "semantic_scholar", "crossref", "arxiv"],
                },
                [state["artifact_ids"]["STG-03"]],
                {},
            )

        return stage("STG-04", "SearchPlan", state, {"st3": state["artifact_ids"]["STG-03"]}, _work)

    def stg05_paper_discovery(state: ResearchGraphState) -> dict[str, Any]:
        search_plan = read_artifact_json(deps.project_root, deps.repo, state["artifact_ids"]["STG-04"])
        proj_cfg = load_project_config(deps.project_root / "project.yaml")

        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            warnings: list[str] = []
            discovered_count = 0
            if deps.discover_online:
                try:
                    pipe = AcademicPipeline(deps.settings)
                    disc_rep, _screen_rep, _recs = pipe.discover_and_screen(
                        project_id=deps.project_id,
                        repo=deps.repo,
                        cfg=proj_cfg,
                        queries=list(search_plan.get("queries") or []),
                        limit_per_provider=5,
                    )
                    discovered_count = disc_rep.deduped_papers
                    warnings.extend(disc_rep.warnings)
                except Exception as exc:
                    warnings.append(f"Online discovery skipped cleanly: {type(exc).__name__}")
            papers, total = deps.repo.list_papers(limit=100, offset=0)
            return (
                {
                    "discovered_online_count": discovered_count,
                    "stored_papers_total": total,
                    "paper_ids": [p.paper_id for p in papers],
                    "warnings": warnings,
                },
                [state["artifact_ids"]["STG-04"]],
                {},
            )

        return stage(
            "STG-05",
            "DiscoveryReport",
            state,
            {"st4": state["artifact_ids"]["STG-04"], "online": deps.discover_online},
            _work,
        )

    def stg06_paper_screening(state: ResearchGraphState) -> dict[str, Any]:
        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            papers, _ = deps.repo.list_papers(limit=200, offset=0)
            active = [p for p in papers if p.retraction_status != "retracted" or p.retraction_override_reason]
            retracted = [p.paper_id for p in papers if p.retraction_status == "retracted" and not p.retraction_override_reason]
            return (
                {
                    "screened_count": len(papers),
                    "active_paper_ids": [p.paper_id for p in active],
                    "retracted_excluded_ids": retracted,
                },
                [state["artifact_ids"]["STG-05"]],
                {},
            )

        return stage("STG-06", "ScreeningReport", state, {"st5": state["artifact_ids"]["STG-05"]}, _work)

    def stg07_paper_acquisition(state: ResearchGraphState) -> dict[str, Any]:
        sources_dir = safe_resolve_under(deps.project_root, "sources")
        pdf_files = sorted(p for p in sources_dir.glob("*.pdf") if p.is_file() and not p.is_symlink())
        pdf_hashes = [sha256_bytes(p.read_bytes()) for p in pdf_files]
        existing_sources = deps.repo.list_sources(source_type="literature")

        def _work(attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            source_ids: list[str] = [str(s["source_id"]) for s in existing_sources]
            seen_hashes: set[str] = {str(s["sha256"]) for s in existing_sources}
            is_syn = (deps.project_root / "sources" / "sample_manifest.json").is_file()
            for pdf_path in pdf_files:
                raw = pdf_path.read_bytes()
                digest, _ = put_blob_bytes(blobs_root, raw)
                if digest in seen_hashes:
                    continue
                seen_hashes.add(digest)
                rel = f"sources/blobs/{digest[:2]}/{digest}"
                art_id = new_uuid()
                src = deps.repo.register_source_file(
                    artifact=ArtifactRecord(
                        artifact_id=art_id,
                        kind="SourcePdf",
                        relative_path=rel,
                        sha256=digest,
                        bytes=len(raw),
                        schema_version=1,
                        producer_stage="STG-07",
                        producer_attempt_id=attempt_id,
                        created_at=utc_now(),
                    ),
                    source_type="literature",
                    access_status="verified_open_access" if is_syn else "user_supplied",
                    origin=f"local://sources/{pdf_path.name}",
                    license_name="CC0-1.0-synthetic-test-fixture" if is_syn else "user-supplied",
                )
                src_id = str(src["source_id"])
                if src_id not in source_ids:
                    source_ids.append(src_id)
            if not source_ids:
                raise ValidationError(
                    "No readable PDF sources found in workspace; upload PDFs in Literature Vault or enable sample fixture.",
                    code="missing_source_pdfs",
                )
            return (
                {"source_ids": source_ids, "count": len(source_ids)},
                [state["artifact_ids"]["STG-06"]],
                {"source_ids": source_ids},
            )

        return stage(
            "STG-07",
            "AcquisitionManifest",
            state,
            {"st6": state["artifact_ids"]["STG-06"], "pdf_hashes": pdf_hashes, "existing": [str(s["sha256"]) for s in existing_sources]},
            _work,
        )

    def stg08_document_parsing(state: ResearchGraphState) -> dict[str, Any]:
        src_ids = list(state["source_ids"])

        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            parsed_docs: list[dict[str, Any]] = []
            for sid in src_ids:
                src = deps.repo.get_source(sid)
                pdf_path = safe_resolve_under(deps.project_root, src.relative_path)
                parsed = parse_pdf_source(
                    pdf_path=pdf_path,
                    source_id=sid,
                    source_hash=src.sha256,
                    use_docling=deps.use_docling,
                )
                parsed_docs.append(parsed.to_artifact_dict())
            return (
                {"parser_version": PARSER_VERSION, "documents": parsed_docs},
                [state["artifact_ids"]["STG-07"]],
                {},
            )

        return stage(
            "STG-08",
            "ParsedDocument",
            state,
            {"st7": state["artifact_ids"]["STG-07"], "src_ids": src_ids, "docling": deps.use_docling},
            _work,
        )

    def stg09_rag_indexing(state: ResearchGraphState) -> dict[str, Any]:
        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            parsed_manifest = read_artifact_json(deps.project_root, deps.repo, state["artifact_ids"]["STG-08"])
            retrieval = RetrievalService(project_root=deps.project_root, research_db_path=deps.repo.db_path)
            gen_id = new_uuid()
            all_chunks: list[ChunkRecord] = []
            source_hashes: list[str] = []
            for doc_dict in parsed_manifest["documents"]:
                parsed = ParsedDocument(
                    source_id=str(doc_dict["source_id"]),
                    source_hash=str(doc_dict["source_hash"]),
                    parser_version=str(doc_dict["parser_version"]),
                    page_count=int(doc_dict["page_count"]),
                    overall_quality=doc_dict["overall_quality"],
                    blocks=[ParsedBlock.model_validate(b) for b in doc_dict["blocks"]],
                    page_summaries=list(doc_dict["page_summaries"]),
                    warnings=list(doc_dict["warnings"]),
                )
                source_hashes.append(parsed.source_hash)
                all_chunks.extend(
                    chunk_parsed_document(
                        parsed,
                        source_type="literature",
                        generation=gen_id,
                    )
                )
            gen_lit = retrieval.index_chunks(
                chunks=all_chunks,
                collection_name=LITERATURE_COLLECTION,
                config_hash=state["config_hash"],
                source_manifest_hash=sha256_json(sorted(source_hashes)),
            )
            orig_summary = retrieval.rebuild_collection_index(collection_name=ORIGINAL_COLLECTION, use_docling=False)
            return (
                {
                    "literature_generation_id": gen_lit,
                    "original_generation_id": orig_summary.generation_id,
                    "literature_chunks": len(all_chunks),
                    "original_chunks": orig_summary.chunk_count,
                    "chunker_version": CHUNKER_VERSION,
                },
                [state["artifact_ids"]["STG-08"]],
                {},
            )

        return stage("STG-09", "IndexManifest", state, {"st8": state["artifact_ids"]["STG-08"]}, _work)

    def stg10_evidence_extraction(state: ResearchGraphState) -> dict[str, Any]:
        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            if deps.simulate_quota_hold:
                raise QuotaExhaustedError("Simulated Gemini quota hold before STG-10.", retry_after_seconds=30)

            proj_cfg = load_project_config(deps.project_root / "project.yaml")
            retrieval = RetrievalService(project_root=deps.project_root, research_db_path=deps.repo.db_path)
            res_support = retrieval.search(
                query=f"{proj_cfg.research.objective} variance precision calibration accuracy",
                source_type="literature",
                collection_name=LITERATURE_COLLECTION,
                top_k=5,
            )
            res_contra = retrieval.search(
                query="limitations false positive multipath roaming drift contrary",
                source_type="literature",
                collection_name=LITERATURE_COLLECTION,
                top_k=5,
            )
            chosen: list[tuple[Any, Literal["supports", "contradicts"], tuple[str, ...]]] = []
            if res_support.hits:
                chosen.append((res_support.hits[0], "supports", ("variance", "accuracy", "calibration", "precision")))
            if res_contra.hits:
                c_hit = next(
                    (h for h in res_contra.hits if not chosen or h.chunk_id != chosen[0][0].chunk_id),
                    res_contra.hits[0],
                )
                chosen.append((c_hit, "contradicts", ("contrary", "false-positive", "false", "limitation", "multipath", "roaming")))

            parsed_manifest = read_artifact_json(deps.project_root, deps.repo, state["artifact_ids"]["STG-08"])
            blocks_by_id: dict[str, ParsedBlock] = {}
            for doc_dict in parsed_manifest["documents"]:
                for b in doc_dict["blocks"]:
                    pb = ParsedBlock.model_validate(b)
                    blocks_by_id[pb.block_id] = pb

            chunks_by_id: dict[str, ChunkRecord] = {}
            with db_session(deps.repo.db_path) as conn:
                for hit, _, _ in chosen:
                    if hit.chunk_id in chunks_by_id:
                        continue
                    row = conn.execute("SELECT * FROM chunks WHERE chunk_id = ?", (hit.chunk_id,)).fetchone()
                    if row is not None:
                        loc = json.loads(str(row["locator_json"]))
                        chunks_by_id[hit.chunk_id] = ChunkRecord(
                            chunk_id=str(row["chunk_id"]),
                            source_id=str(row["source_id"]),
                            source_hash=str(row["source_hash"]),
                            source_type="literature",
                            block_id=str(loc["block_id"]),
                            block_start=int(loc["block_start"]),
                            block_end=int(loc["block_end"]),
                            text=str(row["text"]),
                            embedding_text=str(row["text"]),
                            section_path=tuple(json.loads(str(row["section_path"]))),
                            page_index=int(row["page_index"] or 0),
                            printed_page=loc.get("printed_page"),
                            bbox=tuple(loc["bbox"]) if loc.get("bbox") else None,
                            coordinate_system=str(loc.get("coordinate_system", "pdf-top-left")),
                            eligible_for_evidence=True,
                            generation=str(row["generation"]),
                        )

            records: list[EvidenceRecord] = []
            for hit, rel, kws in chosen:
                span_s, span_e = find_best_sentence_span(hit.text, kws)
                cand = EvidenceCandidate(
                    chunk_id=hit.chunk_id,
                    start=span_s,
                    end=span_e,
                    relation=rel,
                    rationale=f"Verified span supporting '{rel}' relation in {hit.section_path or 'document'}.",
                )
                ev = validate_span(
                    candidate=cand,
                    chunk=chunks_by_id[hit.chunk_id],
                    block=blocks_by_id[hit.block_id],
                )
                records.append(ev)

            if not records:
                raise ValidationError("Hybrid retrieval returned zero verifiable evidence spans.", code="zero_evidence_extracted")

            ev_ids = deps.repo.record_evidence_batch(records)

            verify_and_stage_claim(
                repo=deps.repo,
                proposal=ClaimProposal(
                    text=(
                        "Literature measurements demonstrate quantifiable sensing signal separation "
                        "alongside documented domain-shift and false-positive constraints."
                    ),
                    kind=ClaimType.LITERATURE,
                    evidence_ids=tuple(ev_ids),
                    result_ids=(),
                    uncertainty="Constrained to evaluated experimental geometry and baseline calibration assumptions.",
                ),
            )

            return (
                {"records": [r.model_dump(mode="json") for r in records]},
                [state["artifact_ids"]["STG-09"]],
                {"evidence_ids": ev_ids},
            )

        return stage(
            "STG-10",
            "EvidenceReport",
            state,
            {"st9": state["artifact_ids"]["STG-09"], "simulate_quota_hold": deps.simulate_quota_hold},
            _work,
        )

    def stg11_literature_synthesis(state: ResearchGraphState) -> dict[str, Any]:
        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            matrix = build_literature_comparison_matrix(deps.repo)
            return (
                {"matrix_rows": [m.model_dump(mode="json") for m in matrix]},
                [state["artifact_ids"]["STG-10"]],
                {},
            )

        return stage("STG-11", "LiteratureReport", state, {"st10": state["artifact_ids"]["STG-10"]}, _work)

    def stg12_experimental_analysis(state: ResearchGraphState) -> dict[str, Any]:
        def _work(attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            orig_dir = safe_resolve_under(deps.project_root, "original_work")
            csvs = sorted(p for p in orig_dir.glob("*.csv") if p.is_file() and not p.is_symlink())
            if not csvs:
                raise ValidationError("No CSV datasets in original_work/ for STG-12 analysis.", code="missing_datasets")

            is_syn = (deps.project_root / "sources" / "sample_manifest.json").is_file()
            all_result_ids: list[str] = []
            executed_summaries: list[dict[str, Any]] = []
            first_exp_id: str | None = None

            for csv_path in csvs:
                rel_csv = csv_path.relative_to(deps.project_root).as_posix()
                df = pd.read_csv(csv_path)
                cols = list(df.columns)
                numeric_cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c])]

                recipes_to_run: list[tuple[str, dict[str, Any]]] = []
                if {"occupancy_label", "csi_variance_score"} <= set(cols):
                    recipes_to_run.append(
                        (BINARY_RECIPE_ID, {"label_col": "occupancy_label", "score_col": "csi_variance_score", "threshold": 0.50})
                    )
                    recipes_to_run.append((DESC_RECIPE_ID, {"value_col": "csi_variance_score", "units": "score"}))
                    recipes_to_run.append((OUTLIER_RECIPE_ID, {"value_col": "csi_variance_score", "units": "score"}))
                    if "session_id" in cols:
                        recipes_to_run.append(
                            (
                                COMPARE_RECIPE_ID,
                                {
                                    "group_col": "occupancy_label",
                                    "value_col": "csi_variance_score",
                                    "session_col": "session_id",
                                    "units": "score",
                                },
                            )
                        )
                elif numeric_cols:
                    val_col = numeric_cols[-1]
                    recipes_to_run.append((DESC_RECIPE_ID, {"value_col": val_col, "units": "units"}))
                    recipes_to_run.append((OUTLIER_RECIPE_ID, {"value_col": val_col, "units": "units"}))

                for rec_id, params in recipes_to_run:
                    executed = run_whitelisted_recipe(
                        recipe_id=rec_id,
                        project_root=deps.project_root,
                        relative_csv_path=rel_csv,
                        params_dict=params,
                        is_synthetic=is_syn,
                    )
                    exp_id, saved_res_ids = deps.repo.record_experiment_and_results(
                        recipe_id=executed.recipe_id,
                        dataset_manifest_hash=executed.dataset_manifest_hash,
                        recipe_hash=executed.recipe_hash,
                        params=executed.params,
                        environment=executed.environment,
                        metrics=executed.metrics,
                    )
                    if first_exp_id is None:
                        first_exp_id = exp_id
                    all_result_ids.extend(saved_res_ids)
                    executed_summaries.append({"experiment_id": exp_id, "recipe_id": rec_id, "metric_count": len(saved_res_ids)})

            return (
                {"experiments": executed_summaries, "result_ids": all_result_ids},
                [state["artifact_ids"]["STG-11"]],
                {"experiment_id": first_exp_id, "result_ids": all_result_ids},
            )

        return stage("STG-12", "ExperimentReport", state, {"st11": state["artifact_ids"]["STG-11"]}, _work)

    def stg13_novelty_analysis(state: ResearchGraphState) -> dict[str, Any]:
        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            contrib = propose_contribution_statement(
                repo=deps.repo,
                statement=(
                    "Reproducible deterministic evaluation pipeline combining verified span-anchored literature "
                    "contrast with calibrated multi-recipe dataset analysis under explicit dataset-scope constraints."
                ),
                kind="empirical_observation",
                evidence_ids=list(state["evidence_ids"]),
                result_ids=list(state["result_ids"]),
                limitations=[
                    "Observed quantitative metrics are scoped strictly to the evaluated workspace dataset and configuration.",
                ],
                run_id=deps.run_id,
            )
            return contrib.model_dump(mode="json"), [state["artifact_ids"]["STG-12"]], {}

        return stage("STG-13", "NoveltyReport", state, {"st12": state["artifact_ids"]["STG-12"]}, _work)

    def stg14_paper_outlining(state: ResearchGraphState) -> dict[str, Any]:
        proj_cfg = load_project_config(deps.project_root / "project.yaml")

        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            outline = {
                "objective": proj_cfg.research.objective,
                "sections": [
                    {"section_id": "abstract", "section_kind": "abstract", "order": 1},
                    {"section_id": "introduction", "section_kind": "introduction", "order": 2},
                    {"section_id": "related_work", "section_kind": "related_work", "order": 3},
                    {"section_id": "methodology", "section_kind": "methodology", "order": 4},
                    {"section_id": "results", "section_kind": "results", "order": 5},
                    {"section_id": "conclusion", "section_kind": "conclusion", "order": 6},
                ],
                "evidence_ids": list(state["evidence_ids"]),
                "result_ids": list(state["result_ids"]),
            }
            return outline, [state["artifact_ids"]["STG-13"]], {}

        return stage("STG-14", "ManuscriptOutline", state, {"st13": state["artifact_ids"]["STG-13"]}, _work)

    def stg15_scientific_writing(state: ResearchGraphState) -> dict[str, Any]:
        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            proj_cfg = load_project_config(deps.project_root / "project.yaml")
            is_syn = (deps.project_root / "sources" / "sample_manifest.json").is_file()
            ev_ids = list(state["evidence_ids"])
            res_rows = deps.repo.list_experiment_results(limit=200)
            by_metric = {str(r["metric"]): r for r in res_rows}
            first_res = res_rows[0] if res_rows else None

            narratives = SectionNarrativeDraft(
                introduction_lead=(
                    f"Evaluating {proj_cfg.research.objective} requires strict traceability between empirical "
                    "measurements and prior peer-reviewed findings."
                ),
                related_work_lead=(
                    "Prior studies establish quantitative feasibility under controlled calibration regimes while "
                    "documenting sensitivity to environmental drift and false-positive confounders."
                ),
                methodology_lead=(
                    "All quantitative outcomes are executed exclusively via versioned, deterministic analysis recipes "
                    "bound to immutable SHA-256 dataset digests and exact span-verified source references."
                ),
                discussion_lead=(
                    "Comparing original recipe measurements against conflicting corridor limitations demonstrates why "
                    "per-session calibration and explicit negative-finding retention remain necessary."
                ),
                conclusion_lead=(
                    "The verified artifact trail integrates immutable source spans, multi-recipe statistics, and "
                    "reproducible provenance into a single auditable manuscript package."
                ),
            )
            if deps.provider_adapter is not None or (deps.settings.allow_external_llm and deps.settings.has_gemini_key()):
                gw = ModelGateway(
                    settings=deps.settings,
                    project_repo=deps.repo,
                    blobs_root=blobs_root,
                    provider_adapter=deps.provider_adapter,
                )
                try:
                    gw_res = gw.invoke_structured(
                        stage_id="STG-15",
                        prompt=(
                            f"Write concise scientific section lead sentences (no superlatives or invented metrics) for: "
                            f"{proj_cfg.research.objective}."
                        ),
                        schema=SectionNarrativeDraft,
                        skill_hash=load_skill_hash(deps.skills_root, "STG-15"),
                        input_hash=sha256_json({"st14": state["artifact_ids"]["STG-14"]}),
                        is_cancelled=deps.is_cancelled,
                    )
                    narratives = SectionNarrativeDraft.model_validate(gw_res.output)
                except QuotaExhaustedError:
                    raise
                except Exception as exc:
                    logger.warning("STG-15 LLM narrative fallback to deterministic prose: %s", type(exc).__name__)

            sup_ev = ev_ids[0]
            con_ev = ev_ids[1] if len(ev_ids) > 1 else ev_ids[0]

            # Build Result summary runs + table rows directly from verified SQLite results
            metric_runs: list[Any] = []
            metric_specs: tuple[tuple[str, str, Literal["integer", "decimal_2", "percent_1"]], ...] = (
                ("precision", "precision", "percent_1"),
                ("recall", "recall", "percent_1"),
                ("f1", "F1 score", "decimal_2"),
                ("mean", "cohort mean", "decimal_2"),
            )
            for label_key, disp_name, fmt in metric_specs:
                row = by_metric.get(label_key)
                if row is not None:
                    if metric_runs:
                        metric_runs.append(TextRun(text=", "))
                    metric_runs.extend([TextRun(text=f"{disp_name} "), ResultRun(result_id=str(row["result_id"]), format=fmt)])
            if not metric_runs and first_res is not None:
                metric_runs = [
                    TextRun(text=f"{first_res['metric']} "),
                    ResultRun(result_id=str(first_res["result_id"]), format="decimal_2"),
                ]

            table_rows = [
                [str(r["recipe_id"]), str(r["metric"]), f"{json.loads(str(r['value_json']))}", str(r["units"])]
                for r in res_rows[:10]
            ]

            section_specs: list[tuple[str, str, str, list[SectionBlock]]] = [
                (
                    "abstract",
                    "abstract",
                    "Abstract",
                    [
                        Heading(block_id="abs-h1", level=1, text="Abstract"),
                        Paragraph(
                            block_id="abs-p1",
                            runs=[
                                TextRun(text=f"We investigate {proj_cfg.research.objective} using grounded retrieval "),
                                CitationRun(evidence_ids=[sup_ev]),
                                TextRun(text=" and deterministic empirical evaluation yielding "),
                                *metric_runs,
                                TextRun(text="."),
                            ],
                        ),
                    ],
                ),
                (
                    "introduction",
                    "introduction",
                    "Introduction",
                    [
                        Heading(block_id="intro-h1", level=1, text="Introduction"),
                        Paragraph(
                            block_id="intro-p1",
                            runs=[
                                TextRun(text=narratives.introduction_lead + " "),
                                CitationRun(evidence_ids=[sup_ev]),
                            ],
                        ),
                    ],
                ),
                (
                    "related_work",
                    "related_work",
                    "Related Work",
                    [
                        Heading(block_id="rel-h1", level=1, text="Related Work"),
                        Paragraph(
                            block_id="rel-p1",
                            runs=[
                                TextRun(text=narratives.related_work_lead + " Supporting evidence "),
                                CitationRun(evidence_ids=[sup_ev]),
                                TextRun(text=" and reported limitations "),
                                CitationRun(evidence_ids=[con_ev]),
                                TextRun(text=" bound generalization claims."),
                            ],
                        ),
                    ],
                ),
                (
                    "methodology",
                    "methodology",
                    "Methodology",
                    [
                        Heading(block_id="meth-h1", level=1, text="Methodology"),
                        Paragraph(block_id="meth-p1", runs=[TextRun(text=narratives.methodology_lead)]),
                        LimitationBlock(
                            block_id="meth-lim1",
                            text=(
                                "Sample workspace synthetic calibration fixture: results evaluate software reproducibility only."
                                if is_syn
                                else "Analysis scope is restricted to deterministic whitelisted recipes on registered dataset files."
                            ),
                        ),
                    ],
                ),
                (
                    "results",
                    "results",
                    "Empirical Evaluation & Results",
                    [
                        Heading(block_id="res-h1", level=1, text="Empirical Evaluation & Results"),
                        Paragraph(
                            block_id="res-p1",
                            runs=[
                                TextRun(text="Deterministic multi-recipe evaluation recorded "),
                                *metric_runs,
                                TextRun(text=" while preserving contradictory evidence "),
                                CitationRun(evidence_ids=[con_ev]),
                                TextRun(text="."),
                            ],
                        ),
                        TableRefBlock(
                            block_id="res-tab1",
                            label="Table 1",
                            caption="Verified deterministic analysis results computed across registered recipes.",
                            headers=["Recipe", "Metric", "Value", "Units"],
                            rows=table_rows,
                        ),
                    ],
                ),
                (
                    "conclusion",
                    "conclusion",
                    "Discussion & Conclusion",
                    [
                        Heading(block_id="conc-h1", level=1, text="Discussion & Conclusion"),
                        Paragraph(block_id="conc-p1", runs=[TextRun(text=f"{narratives.discussion_lead} {narratives.conclusion_lead}")]),
                        LimitationBlock(
                            block_id="conc-lim1",
                            text="External validity outside the evaluated recording conditions requires new empirical acquisition and human verification.",
                        ),
                    ],
                ),
            ]

            saved_revs: dict[str, str] = {}
            for sec_id, sec_kind, sec_title, blocks in section_specs:
                doc = SectionDocument(
                    section_id=sec_id,
                    section_kind=sec_kind,
                    title=sec_title,
                    is_synthetic=is_syn,
                    blocks=blocks,
                )
                saved = save_section_document(
                    project_root=deps.project_root,
                    repo=deps.repo,
                    doc=doc,
                    author_kind="agent",
                    check_concurrency=False,
                )
                saved_revs[sec_id] = str(saved["revision_id"])

            m_hash = deps.repo.compute_current_manuscript_hash()
            return (
                {"section_revisions": saved_revs, "manuscript_hash": m_hash},
                [state["artifact_ids"]["STG-14"]],
                {"section_id": "results", "section_revision_id": saved_revs["results"], "section_content_hash": m_hash},
            )

        return stage("STG-15", "SectionAstRevision", state, {"st14": state["artifact_ids"]["STG-14"]}, _work)

    def stg16_figure_generation(state: ResearchGraphState) -> dict[str, Any]:
        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            fig_asset = generate_metrics_figure(
                project_root=deps.project_root,
                repo=deps.repo,
                result_ids=list(state["result_ids"])[:8],
                title="Deterministic Experiment Metrics Overview",
            )
            # Attach FigureRefBlock into results section cleanly
            sec_rows = {str(s["section_id"]): s for s in deps.repo.list_sections()}
            results_meta = sec_rows.get("results")
            if results_meta and results_meta.get("ast_relative_path"):
                res_doc = load_section_ast_by_path(deps.project_root, str(results_meta["ast_relative_path"]))
                if not any(isinstance(b, FigureRefBlock) for b in res_doc.blocks):
                    res_doc.blocks.append(
                        FigureRefBlock(
                            block_id="res-fig1",
                            artifact_id=fig_asset.png_artifact_id,
                            label="Figure 1",
                            caption="Colorblind-safe deterministic overview of evaluated quantitative metrics.",
                            is_synthetic=res_doc.is_synthetic,
                        )
                    )
                    save_section_document(
                        project_root=deps.project_root,
                        repo=deps.repo,
                        doc=res_doc,
                        author_kind="agent",
                        check_concurrency=False,
                    )
            _, bib_entries, _ = build_verified_bibtex(deps.repo, cited_evidence_ids=set(state["evidence_ids"]))
            m_hash = deps.repo.compute_current_manuscript_hash()
            return (
                {
                    "png_artifact_id": fig_asset.png_artifact_id,
                    "svg_artifact_id": fig_asset.svg_artifact_id,
                    "bibtex_entry_count": len(bib_entries),
                    "manuscript_hash": m_hash,
                },
                [state["artifact_ids"]["STG-15"]],
                {"section_content_hash": m_hash},
            )

        return stage("STG-16", "FigureArtifactManifest", state, {"st15": state["artifact_ids"]["STG-15"]}, _work)

    def stg17_peer_review(state: ResearchGraphState) -> dict[str, Any]:
        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            sci = run_six_perspective_review(project_root=deps.project_root, repo=deps.repo)
            style = run_style_review(project_root=deps.project_root, repo=deps.repo)
            return (
                {
                    "scientific_review": sci,
                    "style_review_score": style.get("rubric_total_score"),
                    "style_hard_failure": style.get("hard_failure"),
                },
                [state["artifact_ids"]["STG-16"]],
                {},
            )

        return stage("STG-17", "PeerReviewReport", state, {"st16": state["artifact_ids"]["STG-16"]}, _work)

    def stg18_citation_verification(state: ResearchGraphState) -> dict[str, Any]:
        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            orig = run_originality_check(project_root=deps.project_root, repo=deps.repo)
            findings = evaluate_manuscript_findings(project_root=deps.project_root, repo=deps.repo)
            blocking = [f for f in findings if f["severity"] in {"critical", "major"}]
            return (
                {
                    "originality_status": orig["status"],
                    "blocking_findings_count": len(blocking),
                    "all_findings_count": len(findings),
                },
                [state["artifact_ids"]["STG-17"]],
                {},
            )

        return stage("STG-18", "VerificationReport", state, {"st17": state["artifact_ids"]["STG-17"]}, _work)

    def stg19_scientific_revision(state: ResearchGraphState) -> dict[str, Any]:
        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            snap = create_manuscript_snapshot(
                project_root=deps.project_root,
                repo=deps.repo,
                branch_name="main",
                author_kind="agent",
                run_id=deps.run_id,
            )
            recon = reconcile_outbox(project_root=deps.project_root, repo=deps.repo)
            m_hash = deps.repo.compute_current_manuscript_hash()
            return (
                {
                    "snapshot_id": snap["snapshot_id"],
                    "snapshot_hash": snap["snapshot_hash"],
                    "graph_generation_id": recon["generation_id"],
                    "manuscript_hash": m_hash,
                },
                [state["artifact_ids"]["STG-18"]],
                {"section_content_hash": m_hash},
            )

        return stage("STG-19", "RevisionReport", state, {"st18": state["artifact_ids"]["STG-18"]}, _work)

    def prepare_approval(state: ResearchGraphState) -> dict[str, Any]:
        target_hash = deps.repo.compute_current_manuscript_hash()
        approval = deps.repo.create_or_get_pending_approval(
            run_id=deps.run_id,
            kind=ApprovalKind.FINAL_MANUSCRIPT,
            target_hash=target_hash,
        )
        deps.repo.update_run_status(
            run_id=deps.run_id,
            status=RunStatus.WAITING_APPROVAL,
            active_stage="STG-20",
            event_type="approval.requested",
            event_payload={
                "approval_id": approval.approval_id,
                "kind": approval.kind.value,
                "target_hash": target_hash,
                "section_count": len(deps.repo.list_sections()),
            },
            dedupe_key=f"run:{deps.run_id}:approval_req:{approval.approval_id}",
        )
        return {
            "current_stage": "STG-19",
            "approval_request_id": approval.approval_id,
            "approval_target_hash": target_hash,
            "hold_stage": "STG-20",
            "hold_reason": "Human exact-hash approval required prior to verified STG-20 export.",
        }

    def gate_approval(state: ResearchGraphState) -> dict[str, Any]:
        approval_id = str(state["approval_request_id"])
        expected_hash = str(state["approval_target_hash"])
        current = deps.repo.get_approval(approval_id)
        if current.status == "approved" and current.target_hash == expected_hash:
            return {"outcome": "approved"}
        if current.status == "rejected":
            deps.repo.update_run_status(
                run_id=deps.run_id,
                status=RunStatus.FAILED,
                active_stage="STG-20",
                error_code="approval_rejected",
                dedupe_key=f"run:{deps.run_id}:rejected:{approval_id}",
            )
            reason_note = str((current.decision or {}).get("note") or "Rejected by reviewer")
            return {"outcome": "rejected", "last_error": reason_note}

        decision_payload = interrupt(
            {
                "kind": ApprovalKind.FINAL_MANUSCRIPT.value,
                "approval_id": approval_id,
                "target_hash": expected_hash,
            }
        )
        refreshed = deps.repo.get_approval(approval_id)
        if refreshed.status != "approved" or refreshed.target_hash != expected_hash:
            if isinstance(decision_payload, dict) and decision_payload.get("decision") == "rejected":
                deps.repo.update_run_status(
                    run_id=deps.run_id,
                    status=RunStatus.FAILED,
                    active_stage="STG-20",
                    error_code="approval_rejected",
                    dedupe_key=f"run:{deps.run_id}:rejected:{approval_id}",
                )
                return {"outcome": "rejected", "last_error": "Approval rejected by user"}
            raise ValidationError("Approval decision did not match expected target_hash.", code="stale_approval")
        return {"outcome": "approved"}

    def stg20_paper_export(state: ResearchGraphState) -> dict[str, Any]:
        proj_cfg = load_project_config(deps.project_root / "project.yaml")

        def _work(_attempt_id: str) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
            bundle = export_manuscript_bundle(
                project_root=deps.project_root,
                repo=deps.repo,
                title=f"AETHER Research Report: {proj_cfg.research.objective[:80]}",
                mode="verified",
                compile_pdf=True,
            )
            vault = export_obsidian_vault(project_root=deps.project_root, repo=deps.repo)
            deps.repo.update_run_status(
                run_id=deps.run_id,
                status=RunStatus.COMPLETED_VERIFIED,
                active_stage="STG-20",
                event_type="run.completed",
                event_payload={
                    "manuscript_hash": bundle.manuscript_hash,
                    "bundle_artifact_id": bundle.bundle_artifact_id,
                    "compiler_status": bundle.compiler_status,
                    "pdf_generated": bundle.pdf_generated,
                    "obsidian_files_written": vault["file_count"],
                },
                dedupe_key=f"run:{deps.run_id}:completed_verified",
            )
            return (
                {"export_bundle": bundle.model_dump(mode="json"), "obsidian_vault": vault},
                [state["artifact_ids"]["STG-19"]],
                {"outcome": "completed_verified"},
            )

        return stage("STG-20", "ExportBundleManifest", state, {"st19": state["artifact_ids"]["STG-19"]}, _work)

    def hold_quota(state: ResearchGraphState) -> Command[Any]:
        _ = interrupt(
            {
                "kind": "quota_hold",
                "stage_id": state["hold_stage"],
                "retry_after_seconds": state["retry_after_seconds"] or 60,
                "message": state["hold_reason"],
            }
        )
        target = str(state.get("hold_stage") or "STG-10")
        deps.repo.update_run_status(
            run_id=deps.run_id,
            status=RunStatus.RUNNING,
            active_stage=target,
            dedupe_key=f"run:{deps.run_id}:quota_resumed:{target}:{new_uuid()[:8]}",
        )
        return Command(goto=target)

    def end_terminal(state: ResearchGraphState) -> dict[str, Any]:
        return dict(state)

    def route_after(next_node: str) -> Any:
        def _router(state: ResearchGraphState) -> str:
            if state["outcome"] == "quota_hold":
                return "hold_quota"
            if state["outcome"] in {"failed", "cancelled", "rejected"}:
                return "end_terminal"
            return next_node

        return _router

    builder: StateGraph[ResearchGraphState] = StateGraph(ResearchGraphState)
    nodes = (
        ("STG-01", stg01_workspace),
        ("STG-02", stg02_ingestion),
        ("STG-03", stg03_planning),
        ("STG-04", stg04_search_strategy),
        ("STG-05", stg05_paper_discovery),
        ("STG-06", stg06_paper_screening),
        ("STG-07", stg07_paper_acquisition),
        ("STG-08", stg08_document_parsing),
        ("STG-09", stg09_rag_indexing),
        ("STG-10", stg10_evidence_extraction),
        ("STG-11", stg11_literature_synthesis),
        ("STG-12", stg12_experimental_analysis),
        ("STG-13", stg13_novelty_analysis),
        ("STG-14", stg14_paper_outlining),
        ("STG-15", stg15_scientific_writing),
        ("STG-16", stg16_figure_generation),
        ("STG-17", stg17_peer_review),
        ("STG-18", stg18_citation_verification),
        ("STG-19", stg19_scientific_revision),
        ("prepare_approval", prepare_approval),
        ("gate_approval", gate_approval),
        ("STG-20", stg20_paper_export),
        ("hold_quota", hold_quota),
        ("end_terminal", end_terminal),
    )
    for name, fn in nodes:
        builder.add_node(name, fn)

    builder.add_edge(START, "STG-01")
    linear_chain = [f"STG-{i:02d}" for i in range(1, 20)] + ["prepare_approval"]
    for idx in range(len(linear_chain) - 1):
        src_n, dst_n = linear_chain[idx], linear_chain[idx + 1]
        builder.add_conditional_edges(
            src_n,
            route_after(dst_n),
            {dst_n: dst_n, "hold_quota": "hold_quota", "end_terminal": "end_terminal"},
        )

    builder.add_edge("prepare_approval", "gate_approval")
    builder.add_conditional_edges(
        "gate_approval",
        route_after("STG-20"),
        {"STG-20": "STG-20", "hold_quota": "hold_quota", "end_terminal": "end_terminal"},
    )
    builder.add_edge("STG-20", END)
    builder.add_edge("end_terminal", END)
    return builder.compile(checkpointer=saver)


def execute_full_paper_pipeline(
    *,
    project_root: Path,
    project_id: str,
    run_id: str,
    settings: Settings,
    skills_root: Path,
    use_docling: bool = False,
    simulate_quota_hold: bool = False,
    discover_online: bool = False,
    provider_adapter: GatewayModelAdapter | None = None,
    resume_payload: Any = None,
    retry_checkpoint: bool = False,
    is_cancelled: Any = None,
) -> dict[str, Any]:
    """Run or resume the complete 20-stage (STG-01..STG-20) durable paper pipeline."""
    tree = ensure_project_tree(project_root)
    research_db = tree["database"] / "research.sqlite"
    checkpoints_db = tree["database"] / "checkpoints.sqlite"
    repo = ProjectRepository(research_db, project_id=project_id)
    run_row = repo.get_run(run_id)
    deps = VerticalSliceDeps(
        project_root=project_root,
        project_id=project_id,
        run_id=run_id,
        settings=settings,
        repo=repo,
        skills_root=skills_root,
        use_docling=use_docling,
        simulate_quota_hold=simulate_quota_hold,
        discover_online=discover_online,
        provider_adapter=provider_adapter,
        is_cancelled=is_cancelled or (lambda: False),
    )
    cfg: dict[str, Any] = {
        "configurable": {"thread_id": str(run_row["thread_id"])},
        "recursion_limit": 120,
    }
    initial_state: ResearchGraphState = {
        "project_id": project_id,
        "run_id": run_id,
        "current_stage": "STG-01",
        "outcome": "starting",
        "artifact_ids": {},
        "source_ids": [],
        "evidence_ids": [],
        "result_ids": [],
        "experiment_id": None,
        "section_id": None,
        "section_revision_id": None,
        "section_content_hash": None,
        "approval_request_id": None,
        "approval_target_hash": None,
        "hold_reason": None,
        "hold_stage": None,
        "retry_after_seconds": None,
        "config_hash": str(run_row["config_hash"]),
        "last_error": None,
    }
    conn = sqlite3.connect(str(checkpoints_db), check_same_thread=False)
    try:
        saver = SqliteSaver(conn)
        saver.setup()
        graph = compile_full_paper_graph(deps, saver)
        if resume_payload is not None:
            out: dict[str, Any] = graph.invoke(Command(resume=resume_payload), cfg)
            return out
        if retry_checkpoint:
            existing = graph.get_state(cfg)
            if existing and existing.values:
                out = graph.invoke(None, cfg)
                return out
        out = graph.invoke(initial_state, cfg)
        return out
    finally:
        conn.close()
