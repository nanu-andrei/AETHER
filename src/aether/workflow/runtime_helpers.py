"""Shared durable LangGraph state, stage idempotency, artifact persistence, and span helpers."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict

from aether.config.settings import Settings
from aether.domain.errors import QuotaExhaustedError
from aether.domain.ids import new_uuid, sha256_bytes, sha256_json, utc_now
from aether.domain.schemas import ArtifactRecord
from aether.domain.statuses import RunStatus, StageStatus
from aether.llm.gateway import GatewayModelAdapter
from aether.storage.blobs import put_blob_bytes
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository
from aether.workflow.registry import STAGES_BY_ID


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
    discover_online: bool = False
    provider_adapter: GatewayModelAdapter | None = None
    is_cancelled: Callable[[], bool] = field(default=lambda: False)


def persist_json_artifact(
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


def read_artifact_json(project_root: Path, repo: ProjectRepository, artifact_id: str) -> dict[str, Any]:
    art = repo.get_artifact(artifact_id)
    path = safe_resolve_under(project_root, str(art["relative_path"]))
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def load_skill_hash(skills_root: Path, stage_id: str) -> str:
    spec = STAGES_BY_ID[stage_id]
    path = skills_root.parent / spec.skill_path
    return sha256_bytes(path.read_bytes()) if path.is_file() else sha256_bytes(stage_id.encode("utf-8"))


def run_idempotent_stage(
    deps: VerticalSliceDeps,
    state: ResearchGraphState,
    *,
    stage_id: str,
    workflow_version: str,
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
    skill_hash = load_skill_hash(deps.skills_root, stage_id)
    fingerprint = sha256_json(
        {
            "stage_id": stage_id,
            "workflow_version": workflow_version,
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
        manifest = read_artifact_json(deps.project_root, deps.repo, manifest_id)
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
        manifest_id, _ = persist_json_artifact(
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


def find_best_sentence_span(chunk_text: str, keywords: tuple[str, ...]) -> tuple[int, int]:
    """Deterministically locate the highest-keyword sentence span strictly inside chunk_text."""
    sentences: list[tuple[int, int, str]] = []
    start = 0
    for idx, ch in enumerate(chunk_text):
        if ch in ".!?\n" and idx > start:
            end = idx + 1 if ch != "\n" else idx
            seg = chunk_text[start:end].strip()
            if len(seg) >= 12:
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
