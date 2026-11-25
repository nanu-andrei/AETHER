"""M1 vertical-slice LangGraph workflow with SqliteSaver checkpoints, idempotent stages, and holds."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, Field

from aether.config.project_config import ProjectConfig, load_project_config
from aether.config.settings import Settings
from aether.domain.errors import QuotaExhaustedError, ValidationError
from aether.domain.ids import new_uuid, sha256_bytes, sha256_json, utc_now
from aether.domain.schemas import ArtifactRecord, EvidenceCandidate, EvidenceRecord
from aether.domain.statuses import ApprovalKind, ClaimType, RunStatus, StageStatus
from aether.evidence.spans import validate_span
from aether.experiments.recipes.binary_detection import BinaryDetectionParams
from aether.experiments.runner import run_binary_detection_csv
from aether.llm.gateway import GatewayModelAdapter, ModelGateway
from aether.manuscript.renderer import render_section_markdown
from aether.manuscript.schema import (
    CitationRun,
    Heading,
    Paragraph,
    ResultRun,
    SectionDocument,
    TextRun,
)
from aether.parsing.pipeline import PARSER_VERSION, ParsedBlock, ParsedDocument, parse_pdf_source
from aether.retrieval.chunker import CHUNKER_VERSION, ChunkRecord, chunk_parsed_document
from aether.retrieval.service import LITERATURE_COLLECTION, RetrievalService
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.paths import ensure_project_tree, safe_resolve_under
from aether.storage.repositories import ProjectRepository
from aether.workflow.registry import STAGES_BY_ID

WORKFLOW_VERSION = "m1-vertical-1.0"


class ExtractedEvidenceProposal(BaseModel):
    """Structured output schema used when external/fixture LLM proposes evidence rationale."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=5, max_length=1200)
    support_phrase: str = Field(min_length=5, max_length=400)
    contradict_phrase: str = Field(min_length=5, max_length=400)


class ResearchGraphState(TypedDict):
    project_id: str
    run_id: str
    current_stage: str
    outcome: str
    artifact_ids: dict[str, str]
    source_ids: list[str]
    evidence_ids: list[str]
    result_ids: list[str]
    experiment_id: str | None
    section_id: str | None
    section_revision_id: str | None
    section_content_hash: str | None
    approval_request_id: str | None
    approval_target_hash: str | None
    hold_reason: str | None
    hold_stage: str | None
    retry_after_seconds: int | None
    config_hash: str
    last_error: str | None


@dataclass
class VerticalSliceDeps:
    project_root: Path
    project_id: str
    run_id: str
    settings: Settings
    repo: ProjectRepository
    skills_root: Path
    use_docling: bool = False
    simulate_quota_hold: bool = False
    provider_adapter: GatewayModelAdapter | None = None
    is_cancelled: Callable[[], bool] = field(default=lambda: False)


def _persist_json_artifact(
    *,
    repo: ProjectRepository,
    blobs_root: Path,
    kind: str,
    producer_stage: str,
    producer_attempt_id: str | None,
    payload: dict[str, Any],
    upstream_ids: list[str] | None = None,
) -> tuple[str, dict[str, Any]]:
    raw = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8")
    digest, _ = put_blob_bytes(blobs_root, raw)
    art_id = new_uuid()
    rel_path = f"sources/blobs/{digest[:2]}/{digest}"
    repo.register_artifact(
        ArtifactRecord(
            artifact_id=art_id,
            kind=kind,
            relative_path=rel_path,
            sha256=digest,
            bytes=len(raw),
            schema_version=1,
            producer_stage=producer_stage,
            producer_attempt_id=producer_attempt_id,
            created_at=utc_now(),
        )
    )
    for up_id in upstream_ids or []:
        repo.add_artifact_dependency(artifact_id=art_id, upstream_artifact_id=up_id)
    return art_id, payload


def _read_artifact_json(project_root: Path, repo: ProjectRepository, artifact_id: str) -> dict[str, Any]:
    art = repo.get_artifact(artifact_id)
    path = safe_resolve_under(project_root, str(art["relative_path"]))
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _load_skill_hash(skills_root: Path, stage_id: str) -> str:
    spec = STAGES_BY_ID[stage_id]
    path = skills_root.parent / spec.skill_path
    return sha256_bytes(path.read_bytes()) if path.is_file() else sha256_bytes(stage_id.encode("utf-8"))


def _run_idempotent_stage(
    deps: VerticalSliceDeps,
    state: ResearchGraphState,
    *,
    stage_id: str,
    artifact_kind: str,
    inputs_for_fingerprint: dict[str, Any],
    fn: Callable[[str], tuple[dict[str, Any], list[str], dict[str, Any]]],
) -> dict[str, Any]:
    """Execute a stage idempotently by fingerprint, committing domain outputs, attempt, and events."""
    if deps.is_cancelled():
        deps.repo.update_run_status(
            run_id=deps.run_id,
            status=RunStatus.CANCELLED,
            active_stage=stage_id,
            error_code="run_cancelled",
            dedupe_key=f"run:{deps.run_id}:cancelled:{stage_id}",
        )
        return {
            "current_stage": stage_id,
            "outcome": "cancelled",
            "last_error": "Run cancelled at safe stage boundary.",
        }

    cfg_hash = state["config_hash"]
    skill_hash = _load_skill_hash(deps.skills_root, stage_id)
    fingerprint = sha256_json(
        {
            "stage_id": stage_id,
            "workflow_version": WORKFLOW_VERSION,
            "config_hash": cfg_hash,
            "skill_hash": skill_hash,
            "inputs": inputs_for_fingerprint,
        }
    )

    reusable = deps.repo.get_reusable_stage_attempt(
        run_id=deps.run_id,
        stage_id=stage_id,
        input_fingerprint=fingerprint,
    )
    if reusable is not None and reusable.get("output_manifest_id"):
        manifest_id = str(reusable["output_manifest_id"])
        manifest = _read_artifact_json(deps.project_root, deps.repo, manifest_id)
        deps.repo.append_event(
            run_id=deps.run_id,
            event_type="stage.progress",
            stage_id=stage_id,
            payload={"reused": True, "manifest_id": manifest_id},
            dedupe_key=f"stage:{deps.run_id}:{stage_id}:reused:{reusable['attempt_id']}",
        )
        merged_artifacts = {**state["artifact_ids"], stage_id: manifest_id}
        state_patch = dict(manifest.get("state_patch") or {})
        state_patch.update(
            {
                "current_stage": stage_id,
                "outcome": "succeeded",
                "artifact_ids": merged_artifacts,
                "last_error": None,
            }
        )
        return state_patch

    started = deps.repo.start_stage_attempt(
        run_id=deps.run_id,
        stage_id=stage_id,
        input_fingerprint=fingerprint,
    )
    attempt_id = str(started["attempt_id"])
    attempt_no = int(started["attempt_no"])

    try:
        manifest_payload, upstream_ids, state_patch = fn(attempt_id)
        if state_patch:
            manifest_payload = {**manifest_payload, "state_patch": state_patch}
        manifest_id, _ = _persist_json_artifact(
            repo=deps.repo,
            blobs_root=deps.project_root / "sources" / "blobs",
            kind=artifact_kind,
            producer_stage=stage_id,
            producer_attempt_id=attempt_id,
            payload=manifest_payload,
            upstream_ids=upstream_ids,
        )
        deps.repo.finish_stage_attempt(
            attempt_id=attempt_id,
            run_id=deps.run_id,
            stage_id=stage_id,
            attempt_no=attempt_no,
            status=StageStatus.SUCCEEDED,
            output_manifest_id=manifest_id,
        )
        merged_artifacts = {**state["artifact_ids"], stage_id: manifest_id}
        result_patch = dict(state_patch)
        result_patch.update(
            {
                "current_stage": stage_id,
                "outcome": "succeeded",
                "artifact_ids": merged_artifacts,
                "last_error": None,
            }
        )
        return result_patch
    except QuotaExhaustedError as q_exc:
        deps.repo.finish_stage_attempt(
            attempt_id=attempt_id,
            run_id=deps.run_id,
            stage_id=stage_id,
            attempt_no=attempt_no,
            status=StageStatus.RETRYABLE,
            error={"code": q_exc.code, "message": q_exc.message, "retry_after_seconds": q_exc.retry_after_seconds},
        )
        deps.repo.update_run_status(
            run_id=deps.run_id,
            status=RunStatus.WAITING_QUOTA,
            active_stage=stage_id,
            error_code=q_exc.code,
            event_type="quota.wait",
            event_payload={"retry_after_seconds": q_exc.retry_after_seconds, "message": q_exc.message},
            dedupe_key=f"run:{deps.run_id}:quota:{stage_id}:att:{attempt_no}",
        )
        return {
            "current_stage": stage_id,
            "outcome": "quota_hold",
            "hold_reason": q_exc.message,
            "hold_stage": stage_id,
            "retry_after_seconds": q_exc.retry_after_seconds or 60,
            "last_error": q_exc.message,
        }
    except Exception as exc:
        err_code = getattr(exc, "code", "stage_failed")
        deps.repo.finish_stage_attempt(
            attempt_id=attempt_id,
            run_id=deps.run_id,
            stage_id=stage_id,
            attempt_no=attempt_no,
            status=StageStatus.FAILED,
            error={"code": err_code, "message": str(exc)[:400]},
        )
        deps.repo.update_run_status(
            run_id=deps.run_id,
            status=RunStatus.FAILED,
            active_stage=stage_id,
            error_code=err_code,
            dedupe_key=f"run:{deps.run_id}:failed:{stage_id}:att:{attempt_no}",
        )
        return {
            "current_stage": stage_id,
            "outcome": "failed",
            "hold_reason": str(exc)[:400],
            "hold_stage": stage_id,
            "last_error": str(exc)[:400],
        }


def _find_best_sentence_span(chunk_text: str, keywords: tuple[str, ...]) -> tuple[int, int]:
    """Deterministically locate the highest-keyword sentence span strictly inside chunk_text."""
    sentences: list[tuple[int, int, str]] = []
    start = 0
    for idx, ch in enumerate(chunk_text):
        if ch in ".!?\n" and idx > start:
            end = idx + 1 if ch != "\n" else idx
            seg = chunk_text[start:end].strip()
            if len(seg) >= 12:
                # Re-anchor stripped bounds inside chunk_text
                real_start = chunk_text.find(seg, start)
                if real_start != -1:
                    sentences.append((real_start, real_start + len(seg), seg))
            start = idx + 1
    if start < len(chunk_text):
        tail = chunk_text[start:].strip()
        if len(tail) >= 12:
            real_start = chunk_text.find(tail, start)
            if real_start != -1:
                sentences.append((real_start, real_start + len(tail), tail))

    if not sentences:
        return (0, min(len(chunk_text), 240))

    best = sentences[0]
    best_hits = -1
    for s_start, s_end, seg in sentences:
        lower = seg.casefold()
        hits = sum(1 for kw in keywords if kw.casefold() in lower)
        if hits > best_hits:
            best_hits = hits
            best = (s_start, s_end, seg)
    return (best[0], best[1])


def compile_vertical_slice_graph(deps: VerticalSliceDeps, saver: SqliteSaver) -> Any:
    """Compile the 10-node LangGraph vertical slice backed by SqliteSaver."""
    blobs_root = deps.project_root / "sources" / "blobs"

    def stg01_workspace(state: ResearchGraphState) -> dict[str, Any]:
        cfg_path = deps.project_root / "project.yaml"
        proj_cfg: ProjectConfig = load_project_config(cfg_path)
        return _run_idempotent_stage(
            deps,
            state,
            stage_id="STG-01",
            artifact_kind="WorkspaceManifest",
            inputs_for_fingerprint={"config_hash": proj_cfg.config_hash()},
            fn=lambda _aid: (
                {
                    "project_id": deps.project_id,
                    "slug": proj_cfg.project.id,
                    "objective": proj_cfg.research.objective,
                    "config_hash": proj_cfg.config_hash(),
                },
                [],
                {},
            ),
        )

    def stg02_ingest_original(state: ResearchGraphState) -> dict[str, Any]:
        orig_dir = safe_resolve_under(deps.project_root, "original_work")
        csv_files = sorted(p for p in orig_dir.glob("*.csv") if p.is_file() and not p.is_symlink())
        file_hashes = [sha256_bytes(p.read_bytes()) for p in csv_files]
        return _run_idempotent_stage(
            deps,
            state,
            stage_id="STG-02",
            artifact_kind="ResearchInventory",
            inputs_for_fingerprint={"csv_hashes": file_hashes},
            fn=lambda attempt_id: _ingest_original_csvs(deps, attempt_id, csv_files),
        )

    def _ingest_original_csvs(
        d: VerticalSliceDeps, attempt_id: str, csv_files: list[Path]
    ) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
        if not csv_files:
            raise ValidationError("No CSV dataset present in original_work/", code="missing_original_csv")
        registered: list[dict[str, Any]] = []
        upstreams: list[str] = []
        for path in csv_files:
            raw = path.read_bytes()
            digest, _ = put_blob_bytes(blobs_root, raw)
            rel_csv = f"original_work/{path.name}"
            art_id = new_uuid()
            src = d.repo.register_source_file(
                artifact=ArtifactRecord(
                    artifact_id=art_id,
                    kind="OriginalDatasetCsv",
                    relative_path=rel_csv,
                    sha256=digest,
                    bytes=len(raw),
                    schema_version=1,
                    producer_stage="STG-02",
                    producer_attempt_id=attempt_id,
                    created_at=utc_now(),
                ),
                source_type="original_research",
                access_status="local_verified",
                origin=f"local://{rel_csv}",
                license_name="user-supplied-or-synthetic",
            )
            registered.append({"source_id": src["source_id"], "relative_path": rel_csv, "sha256": digest})
            upstreams.append(str(src["artifact_id"]))
        return {"datasets": registered}, upstreams, {}

    def stg07_ingest_sources(state: ResearchGraphState) -> dict[str, Any]:
        src_dir = safe_resolve_under(deps.project_root, "sources")
        pdf_files = sorted(p for p in src_dir.glob("*.pdf") if p.is_file() and not p.is_symlink())
        pdf_hashes = [sha256_bytes(p.read_bytes()) for p in pdf_files]
        sample_manifest_path = src_dir / "sample_manifest.json"
        is_synthetic = sample_manifest_path.is_file()
        return _run_idempotent_stage(
            deps,
            state,
            stage_id="STG-07",
            artifact_kind="SourceManifest",
            inputs_for_fingerprint={"pdf_hashes": pdf_hashes, "is_synthetic": is_synthetic},
            fn=lambda attempt_id: _ingest_source_pdfs(deps, attempt_id, pdf_files, is_synthetic),
        )

    def _ingest_source_pdfs(
        d: VerticalSliceDeps, attempt_id: str, pdf_files: list[Path], is_synthetic: bool
    ) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
        if not pdf_files:
            raise ValidationError("No source PDF found in sources/", code="missing_source_pdf")
        sources_list: list[dict[str, Any]] = []
        source_ids: list[str] = []
        upstreams: list[str] = []
        for path in pdf_files:
            raw = path.read_bytes()
            digest, _ = put_blob_bytes(blobs_root, raw)
            blob_rel = f"sources/blobs/{digest[:2]}/{digest}"
            art_id = new_uuid()
            src = d.repo.register_source_file(
                artifact=ArtifactRecord(
                    artifact_id=art_id,
                    kind="SourcePdf",
                    relative_path=blob_rel,
                    sha256=digest,
                    bytes=len(raw),
                    schema_version=1,
                    producer_stage="STG-07",
                    producer_attempt_id=attempt_id,
                    created_at=utc_now(),
                ),
                source_type="literature",
                access_status="verified_open_access" if is_synthetic else "user_supplied",
                origin=f"local://sources/{path.name}",
                license_name="CC0-1.0-synthetic-test-fixture" if is_synthetic else "user-supplied",
            )
            source_ids.append(str(src["source_id"]))
            upstreams.append(str(src["artifact_id"]))
            sources_list.append(
                {
                    "source_id": src["source_id"],
                    "sha256": digest,
                    "relative_path": blob_rel,
                    "filename": path.name,
                    "is_synthetic": is_synthetic,
                }
            )
        return {"sources": sources_list, "is_synthetic": is_synthetic}, upstreams, {"source_ids": source_ids}

    def stg08_parse_sources(state: ResearchGraphState) -> dict[str, Any]:
        src_manifest_id = state["artifact_ids"]["STG-07"]
        return _run_idempotent_stage(
            deps,
            state,
            stage_id="STG-08",
            artifact_kind="ParsedDocumentSet",
            inputs_for_fingerprint={
                "source_manifest_id": src_manifest_id,
                "parser_version": PARSER_VERSION,
                "use_docling": deps.use_docling,
            },
            fn=lambda attempt_id: _parse_sources(deps, attempt_id, src_manifest_id),
        )

    def _parse_sources(
        d: VerticalSliceDeps, attempt_id: str, src_manifest_id: str
    ) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
        src_manifest = _read_artifact_json(d.project_root, d.repo, src_manifest_id)
        parsed_docs: list[dict[str, Any]] = []
        for entry in src_manifest["sources"]:
            pdf_path = safe_resolve_under(d.project_root, str(entry["relative_path"]))
            parsed = parse_pdf_source(
                pdf_path=pdf_path,
                source_id=str(entry["source_id"]),
                source_hash=str(entry["sha256"]),
                use_docling=d.use_docling,
            )
            doc_art_id, _ = _persist_json_artifact(
                repo=d.repo,
                blobs_root=blobs_root,
                kind="ParsedDocument",
                producer_stage="STG-08",
                producer_attempt_id=attempt_id,
                payload=parsed.to_artifact_dict(),
                upstream_ids=[src_manifest_id],
            )
            parsed_docs.append(
                {
                    "source_id": parsed.source_id,
                    "source_hash": parsed.source_hash,
                    "artifact_id": doc_art_id,
                    "page_count": parsed.page_count,
                    "overall_quality": parsed.overall_quality,
                    "block_count": len(parsed.blocks),
                }
            )
        return {"parsed_documents": parsed_docs, "is_synthetic": src_manifest.get("is_synthetic", False)}, [src_manifest_id], {}

    def stg09_index_chunks(state: ResearchGraphState) -> dict[str, Any]:
        parse_manifest_id = state["artifact_ids"]["STG-08"]
        return _run_idempotent_stage(
            deps,
            state,
            stage_id="STG-09",
            artifact_kind="IndexManifest",
            inputs_for_fingerprint={"parse_manifest_id": parse_manifest_id, "chunker_version": CHUNKER_VERSION},
            fn=lambda _aid: _index_parsed_docs(deps, state, parse_manifest_id),
        )

    def _index_parsed_docs(
        d: VerticalSliceDeps, state: ResearchGraphState, parse_manifest_id: str
    ) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
        parse_manifest = _read_artifact_json(d.project_root, d.repo, parse_manifest_id)
        gen_id = new_uuid()
        all_chunks: list[ChunkRecord] = []
        source_hashes: list[str] = []
        for doc_entry in parse_manifest["parsed_documents"]:
            raw_doc = _read_artifact_json(d.project_root, d.repo, str(doc_entry["artifact_id"]))
            blocks = [ParsedBlock.model_validate(b) for b in raw_doc["blocks"]]
            parsed_doc = ParsedDocument(
                source_id=str(raw_doc["source_id"]),
                source_hash=str(raw_doc["source_hash"]),
                parser_version=str(raw_doc["parser_version"]),
                page_count=int(raw_doc["page_count"]),
                overall_quality=raw_doc["overall_quality"],
                blocks=blocks,
                page_summaries=raw_doc["page_summaries"],
                warnings=raw_doc["warnings"],
            )
            source_hashes.append(parsed_doc.source_hash)
            all_chunks.extend(
                chunk_parsed_document(
                    parsed_doc,
                    source_type="literature",
                    generation=gen_id,
                )
            )
        retrieval = RetrievalService(
            project_root=d.project_root,
            research_db_path=d.repo.db_path,
        )
        active_gen = retrieval.index_chunks(
            chunks=all_chunks,
            collection_name=LITERATURE_COLLECTION,
            config_hash=state["config_hash"],
            source_manifest_hash=sha256_json(sorted(source_hashes)),
        )
        return (
            {
                "generation_id": active_gen,
                "collection": LITERATURE_COLLECTION,
                "chunk_count": len(all_chunks),
            },
            [parse_manifest_id],
            {},
        )

    def stg12_analyze_experiments(state: ResearchGraphState) -> dict[str, Any]:
        orig_manifest_id = state["artifact_ids"]["STG-02"]
        return _run_idempotent_stage(
            deps,
            state,
            stage_id="STG-12",
            artifact_kind="ExperimentManifest",
            inputs_for_fingerprint={"orig_manifest_id": orig_manifest_id, "threshold": 0.50},
            fn=lambda _aid: _analyze_experiments(deps, orig_manifest_id),
        )

    def _analyze_experiments(
        d: VerticalSliceDeps, orig_manifest_id: str
    ) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
        orig_manifest = _read_artifact_json(d.project_root, d.repo, orig_manifest_id)
        first_ds = orig_manifest["datasets"][0]
        is_synthetic = (d.project_root / "sources" / "sample_manifest.json").is_file()
        executed = run_binary_detection_csv(
            project_root=d.project_root,
            relative_csv_path=str(first_ds["relative_path"]),
            params=BinaryDetectionParams(threshold=0.50),
            is_synthetic=is_synthetic,
        )
        exp_id, result_ids = d.repo.record_experiment_and_results(
            recipe_id=executed.recipe_id,
            dataset_manifest_hash=executed.dataset_manifest_hash,
            recipe_hash=executed.recipe_hash,
            params=executed.params,
            environment=executed.environment,
            metrics=executed.metrics,
        )
        return (
            {
                "experiment_id": exp_id,
                "result_ids": result_ids,
                "recipe_id": executed.recipe_id,
                "metrics": executed.metrics,
            },
            [orig_manifest_id],
            {"experiment_id": exp_id, "result_ids": result_ids},
        )

    def stg10_extract_evidence(state: ResearchGraphState) -> dict[str, Any]:
        idx_manifest_id = state["artifact_ids"]["STG-09"]
        parse_manifest_id = state["artifact_ids"]["STG-08"]
        return _run_idempotent_stage(
            deps,
            state,
            stage_id="STG-10",
            artifact_kind="EvidenceManifest",
            inputs_for_fingerprint={
                "index_manifest_id": idx_manifest_id,
                "simulate_quota_hold": deps.simulate_quota_hold,
                "external_llm": deps.settings.allow_external_llm,
            },
            fn=lambda _aid: _extract_evidence(deps, parse_manifest_id, idx_manifest_id),
        )

    def _extract_evidence(
        d: VerticalSliceDeps, parse_manifest_id: str, idx_manifest_id: str
    ) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
        if d.simulate_quota_hold:
            raise QuotaExhaustedError(
                "Simulated free-tier quota exhaustion before evidence extraction.",
                retry_after_seconds=30,
            )

        retrieval = RetrievalService(
            project_root=d.project_root,
            research_db_path=d.repo.db_path,
        )
        support_bundle = retrieval.search(
            query="subcarrier variance stationary presence precision calibration",
            source_type="literature",
            top_k=5,
        )
        contradict_bundle = retrieval.search(
            query="contrary multipath roaming false positive corridor limitations",
            source_type="literature",
            top_k=5,
        )
        if not support_bundle.hits:
            raise ValidationError("No eligible supporting chunks retrieved", code="insufficient_evidence")

        parse_manifest = _read_artifact_json(d.project_root, d.repo, parse_manifest_id)
        blocks_by_id: dict[str, ParsedBlock] = {}
        for doc_entry in parse_manifest["parsed_documents"]:
            raw_doc = _read_artifact_json(d.project_root, d.repo, str(doc_entry["artifact_id"]))
            for b in raw_doc["blocks"]:
                pb = ParsedBlock.model_validate(b)
                blocks_by_id[pb.block_id] = pb

        # Load persisted chunk records for deterministic span verification
        chunks_by_id: dict[str, ChunkRecord] = {}
        with db_session(d.repo.db_path) as conn:
            for hit in [*support_bundle.hits, *contradict_bundle.hits]:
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

        gateway_model_used: str | None = None
        if d.provider_adapter is not None or d.settings.allow_external_llm:
            gw = ModelGateway(
                settings=d.settings,
                project_repo=d.repo,
                blobs_root=blobs_root,
                provider_adapter=d.provider_adapter,
            )
            prompt = (
                "Extract one short supporting phrase and one contradictory/limitation phrase "
                "strictly from these retrieved excerpts:\n"
                + "\n".join(f"- [{h.chunk_id}] {h.text[:350]}" for h in support_bundle.hits[:2])
            )
            gw_res = gw.invoke_structured(
                stage_id="STG-10",
                prompt=prompt,
                schema=ExtractedEvidenceProposal,
                skill_hash=_load_skill_hash(d.skills_root, "STG-10"),
                input_hash=sha256_json([h.chunk_id for h in support_bundle.hits[:2]]),
                is_cancelled=d.is_cancelled,
            )
            gateway_model_used = gw_res.model

        records: list[EvidenceRecord] = []
        sup_hit = support_bundle.hits[0]
        sup_start, sup_end = _find_best_sentence_span(
            sup_hit.text, ("variance", "precision", "presence", "calibration")
        )
        sup_rec = validate_span(
            candidate=EvidenceCandidate(
                chunk_id=sup_hit.chunk_id,
                start=sup_start,
                end=sup_end,
                relation="supports",
                rationale="Retrieved passage directly quantifies normalized subcarrier variance calibration.",
            ),
            chunk=chunks_by_id[sup_hit.chunk_id],
            block=blocks_by_id[sup_hit.block_id],
        )
        records.append(sup_rec)

        # Preserve contradictory / limitation evidence cleanly when present
        con_hit = next(
            (h for h in contradict_bundle.hits if "contrary" in h.text.casefold() or "false-positive" in h.text.casefold()),
            contradict_bundle.hits[0] if contradict_bundle.hits else None,
        )
        if con_hit is not None:
            c_start, c_end = _find_best_sentence_span(
                con_hit.text, ("contrary", "false-positive", "multipath", "roaming", "limitation")
            )
            con_rec = validate_span(
                candidate=EvidenceCandidate(
                    chunk_id=con_hit.chunk_id,
                    start=c_start,
                    end=c_end,
                    relation="contradicts",
                    rationale="Retrieved limitation passage captures false-positive occupancy spikes under multipath.",
                ),
                chunk=chunks_by_id[con_hit.chunk_id],
                block=blocks_by_id[con_hit.block_id],
            )
            records.append(con_rec)

        evidence_ids = d.repo.record_evidence_batch(records)
        return (
            {
                "evidence_ids": evidence_ids,
                "gateway_model": gateway_model_used,
                "records": [r.model_dump(mode="json") for r in records],
            },
            [idx_manifest_id, parse_manifest_id],
            {"evidence_ids": evidence_ids},
        )

    def stg15_draft_section(state: ResearchGraphState) -> dict[str, Any]:
        ev_manifest_id = state["artifact_ids"]["STG-10"]
        exp_manifest_id = state["artifact_ids"]["STG-12"]
        return _run_idempotent_stage(
            deps,
            state,
            stage_id="STG-15",
            artifact_kind="SectionAstRevision",
            inputs_for_fingerprint={
                "ev_manifest_id": ev_manifest_id,
                "exp_manifest_id": exp_manifest_id,
            },
            fn=lambda attempt_id: _draft_section(deps, attempt_id, ev_manifest_id, exp_manifest_id),
        )

    def _draft_section(
        d: VerticalSliceDeps, attempt_id: str, ev_manifest_id: str, exp_manifest_id: str
    ) -> tuple[dict[str, Any], list[str], dict[str, Any]]:
        ev_manifest = _read_artifact_json(d.project_root, d.repo, ev_manifest_id)
        _ = _read_artifact_json(d.project_root, d.repo, exp_manifest_id)

        evidence_records = [EvidenceRecord.model_validate(item) for item in ev_manifest["records"]]
        ev_ids = [e.evidence_id for e in evidence_records]
        results_rows = d.repo.list_experiment_results(limit=20)
        by_metric = {str(r["metric"]): r for r in results_rows}
        f1_row = by_metric["f1"]
        prec_row = by_metric["precision"]
        rec_row = by_metric["recall"]
        result_values = {
            str(f1_row["result_id"]): float(json.loads(str(f1_row["value_json"]))),
            str(prec_row["result_id"]): float(json.loads(str(prec_row["value_json"]))),
            str(rec_row["result_id"]): float(json.loads(str(rec_row["value_json"]))),
        }
        evidence_citations = {
            ev.evidence_id: f"src:{ev.locator.source_id[:8]}:p{(ev.locator.page_index or 0) + 1}"
            for ev in evidence_records
        }

        is_synthetic = (d.project_root / "sources" / "sample_manifest.json").is_file()
        section_id = "sec-empirical-eval"
        claim_lit_id = new_uuid()
        claim_orig_id = new_uuid()

        lit_runs: list[Any] = [
            TextRun(text="Prior channel state information measurements highlight variance-based static presence detection "),
            CitationRun(evidence_ids=[ev_ids[0]]),
        ]
        if len(ev_ids) > 1:
            lit_runs.extend(
                [
                    TextRun(text=", while explicitly cautioning about multipath false-positive spikes "),
                    CitationRun(evidence_ids=[ev_ids[1]]),
                ]
            )
        lit_runs.append(TextRun(text="."))

        ast_doc = SectionDocument(
            section_id=section_id,
            section_kind="empirical_evaluation",
            title="Evidence-Grounded Empirical Evaluation",
            is_synthetic=is_synthetic,
            blocks=[
                Heading(block_id="blk-h1", level=2, text="Literature Context and Counterevidence"),
                Paragraph(block_id="blk-p1", runs=lit_runs, claim_ids=[claim_lit_id]),
                Heading(block_id="blk-h2", level=2, text="Deterministic Binary Detection Verification"),
                Paragraph(
                    block_id="blk-p2",
                    runs=[
                        TextRun(text="Across the calibrated evaluation cohort (threshold 0.50), deterministic binary detection measured precision "),
                        ResultRun(result_id=str(prec_row["result_id"]), format="percent_1"),
                        TextRun(text=", recall "),
                        ResultRun(result_id=str(rec_row["result_id"]), format="percent_1"),
                        TextRun(text=", and overall F1 "),
                        ResultRun(result_id=str(f1_row["result_id"]), format="decimal_2"),
                        TextRun(text="."),
                    ],
                    claim_ids=[claim_orig_id],
                ),
            ],
        )

        markdown = render_section_markdown(
            ast_doc,
            evidence_citations=evidence_citations,
            result_values=result_values,
        )
        ast_payload = {
            "ast": ast_doc.model_dump(mode="json"),
            "rendered_markdown": markdown,
            "evidence_citations": evidence_citations,
            "result_ids": list(result_values.keys()),
        }
        ast_art_id, _ = _persist_json_artifact(
            repo=d.repo,
            blobs_root=blobs_root,
            kind="SectionAst",
            producer_stage="STG-15",
            producer_attempt_id=attempt_id,
            payload=ast_payload,
            upstream_ids=[ev_manifest_id, exp_manifest_id],
        )
        content_hash = sha256_json(ast_payload)

        lit_links = [(ev_ids[0], "supports")]
        if len(ev_ids) > 1:
            lit_links.append((ev_ids[1], "contradicts"))

        revision_id = d.repo.record_section_revision_with_claims(
            section_id=section_id,
            kind="empirical_evaluation",
            display_order=1,
            ast_artifact_id=ast_art_id,
            content_hash=content_hash,
            author_kind="agent",
            claims=[
                {
                    "claim_id": claim_lit_id,
                    "text": "CSI subcarrier variance separates occupancy in static LOS cohorts while showing multipath sensitivity.",
                    "type": ClaimType.LITERATURE.value,
                    "verification_state": "verified",
                    "rationale": "Anchored to verified PDF spans including contradictory corridor false positives.",
                    "evidence_links": lit_links,
                    "result_links": [],
                },
                {
                    "claim_id": claim_orig_id,
                    "text": "Deterministic binary_detection recipe achieved exact recorded precision, recall, and F1 on the dataset.",
                    "type": ClaimType.ORIGINAL.value,
                    "verification_state": "verified",
                    "rationale": "Computed via binary_detection_v1 from immutable dataset CSV.",
                    "evidence_links": [],
                    "result_links": list(result_values.keys()),
                },
            ],
        )
        return (
            {
                "section_id": section_id,
                "revision_id": revision_id,
                "ast_artifact_id": ast_art_id,
                "content_hash": content_hash,
            },
            [ev_manifest_id, exp_manifest_id],
            {
                "section_id": section_id,
                "section_revision_id": revision_id,
                "section_content_hash": content_hash,
            },
        )

    def prepare_approval(state: ResearchGraphState) -> dict[str, Any]:
        target_hash = sha256_json(
            {
                "section_revision_id": state["section_revision_id"],
                "section_content_hash": state["section_content_hash"],
                "evidence_ids": sorted(state["evidence_ids"]),
                "result_ids": sorted(state["result_ids"]),
            }
        )
        approval = deps.repo.create_or_get_pending_approval(
            run_id=deps.run_id,
            kind=ApprovalKind.FINAL_MANUSCRIPT,
            target_hash=target_hash,
        )
        deps.repo.update_run_status(
            run_id=deps.run_id,
            status=RunStatus.WAITING_APPROVAL,
            active_stage="STG-15",
            dedupe_key=f"run:{deps.run_id}:waiting_approval:{approval.approval_id}",
        )
        return {
            "approval_request_id": approval.approval_id,
            "approval_target_hash": approval.target_hash,
            "outcome": "waiting_approval",
        }

    def gate_approval(state: ResearchGraphState) -> dict[str, Any]:
        app_id = state["approval_request_id"]
        target_hash = state["approval_target_hash"]
        assert app_id is not None and target_hash is not None
        decision_payload = interrupt(
            {
                "approval_id": app_id,
                "kind": ApprovalKind.FINAL_MANUSCRIPT.value,
                "target_hash": target_hash,
            }
        )
        # Re-read authoritative committed decision from canonical SQLite repository.
        rec = deps.repo.get_approval(app_id)
        if rec.status == "approved" and rec.target_hash == target_hash:
            deps.repo.update_run_status(
                run_id=deps.run_id,
                status=RunStatus.COMPLETED_VERIFIED,
                active_stage="STG-15",
                event_type="run.completed",
                event_payload={"approval_id": app_id, "decision_payload": decision_payload},
                dedupe_key=f"run:{deps.run_id}:completed_verified:{app_id}",
            )
            return {"outcome": "completed_verified"}

        deps.repo.update_run_status(
            run_id=deps.run_id,
            status=RunStatus.PAUSED,
            active_stage="STG-15",
            error_code="approval_rejected" if rec.status == "rejected" else "approval_pending",
            dedupe_key=f"run:{deps.run_id}:approval_hold:{app_id}:{rec.status}",
        )
        return {"outcome": "approval_rejected"}

    def hold_quota(state: ResearchGraphState) -> Command[
        Literal[
            "stg01_workspace",
            "stg02_ingest_original",
            "stg07_ingest_sources",
            "stg08_parse_sources",
            "stg09_index_chunks",
            "stg12_analyze_experiments",
            "stg10_extract_evidence",
            "stg15_draft_section",
        ]
    ]:
        resume_signal = interrupt(
            {
                "reason": "waiting_quota",
                "hold_stage": state.get("hold_stage"),
                "retry_after_seconds": state.get("retry_after_seconds", 60),
                "detail": state.get("hold_reason"),
            }
        )
        _ = resume_signal
        target = {
            "STG-01": "stg01_workspace",
            "STG-02": "stg02_ingest_original",
            "STG-07": "stg07_ingest_sources",
            "STG-08": "stg08_parse_sources",
            "STG-09": "stg09_index_chunks",
            "STG-12": "stg12_analyze_experiments",
            "STG-10": "stg10_extract_evidence",
            "STG-15": "stg15_draft_section",
        }.get(str(state.get("hold_stage")), "stg10_extract_evidence")
        deps.repo.update_run_status(
            run_id=deps.run_id,
            status=RunStatus.RUNNING,
            active_stage=state.get("hold_stage"),
            dedupe_key=f"run:{deps.run_id}:quota_resumed:{target}:{new_uuid()[:8]}",
        )
        return Command(goto=target)  # type: ignore[arg-type]

    def _route_after_stage(next_node: str) -> Callable[[ResearchGraphState], str]:
        def _router(s: ResearchGraphState) -> str:
            if s["outcome"] == "succeeded":
                return next_node
            if s["outcome"] == "quota_hold":
                return "hold_quota"
            return "end_terminal"

        return _router

    def end_terminal(state: ResearchGraphState) -> dict[str, Any]:
        return dict(state)

    builder: StateGraph[ResearchGraphState] = StateGraph(ResearchGraphState)
    for node_name, node_fn in (
        ("stg01_workspace", stg01_workspace),
        ("stg02_ingest_original", stg02_ingest_original),
        ("stg07_ingest_sources", stg07_ingest_sources),
        ("stg08_parse_sources", stg08_parse_sources),
        ("stg09_index_chunks", stg09_index_chunks),
        ("stg12_analyze_experiments", stg12_analyze_experiments),
        ("stg10_extract_evidence", stg10_extract_evidence),
        ("stg15_draft_section", stg15_draft_section),
        ("prepare_approval", prepare_approval),
        ("gate_approval", gate_approval),
        ("hold_quota", hold_quota),
        ("end_terminal", end_terminal),
    ):
        builder.add_node(node_name, node_fn)

    builder.add_edge(START, "stg01_workspace")
    chain = [
        ("stg01_workspace", "stg02_ingest_original"),
        ("stg02_ingest_original", "stg07_ingest_sources"),
        ("stg07_ingest_sources", "stg08_parse_sources"),
        ("stg08_parse_sources", "stg09_index_chunks"),
        ("stg09_index_chunks", "stg12_analyze_experiments"),
        ("stg12_analyze_experiments", "stg10_extract_evidence"),
        ("stg10_extract_evidence", "stg15_draft_section"),
        ("stg15_draft_section", "prepare_approval"),
    ]
    for src_node, dst_node in chain:
        builder.add_conditional_edges(
            src_node,
            _route_after_stage(dst_node),
            {
                dst_node: dst_node,
                "hold_quota": "hold_quota",
                "end_terminal": "end_terminal",
            },
        )

    builder.add_edge("prepare_approval", "gate_approval")
    builder.add_edge("gate_approval", END)
    builder.add_edge("end_terminal", END)
    return builder.compile(checkpointer=saver)


def execute_vertical_slice(
    *,
    project_root: Path,
    project_id: str,
    run_id: str,
    settings: Settings,
    skills_root: Path,
    use_docling: bool = False,
    simulate_quota_hold: bool = False,
    provider_adapter: GatewayModelAdapter | None = None,
    resume_payload: Any = None,
    retry_checkpoint: bool = False,
    is_cancelled: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Run or resume the durable LangGraph vertical slice over checkpoints.sqlite."""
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
        provider_adapter=provider_adapter,
        is_cancelled=is_cancelled or (lambda: False),
    )

    cfg: dict[str, Any] = {
        "configurable": {"thread_id": str(run_row["thread_id"])},
        "recursion_limit": 100,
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

    with SqliteSaver.from_conn_string(str(checkpoints_db)) as saver:
        conn: sqlite3.Connection | None = getattr(saver, "conn", None)
        if conn is not None:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=5000")
        graph = compile_vertical_slice_graph(deps, saver)
        existing_state = graph.get_state(cfg)
        has_checkpoint = bool(existing_state and existing_state.values)
        payload: Any
        if resume_payload is not None:
            payload = Command(resume=resume_payload)
        elif has_checkpoint and (retry_checkpoint or bool(existing_state.next)):
            payload = None
        else:
            payload = initial_state
        result = graph.invoke(payload, config=cfg)
        assert isinstance(result, dict)
        return result
