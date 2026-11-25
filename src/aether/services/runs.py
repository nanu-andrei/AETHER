"""Application service coordinating sample fixtures, uploads, runs, approvals, and projections."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any, BinaryIO

from aether.config.project_config import load_project_config
from aether.config.settings import Settings
from aether.domain.errors import InvalidStateTransitionError, ValidationError
from aether.domain.ids import WINDOWS_RESERVED_STEMS, new_uuid, sha256_bytes, utc_now_iso
from aether.domain.schemas import (
    ApprovalRecord,
    EvidenceSummary,
    ExperimentResultSummary,
    RunDetailResponse,
    RunSummary,
    SampleSetupResponse,
    SectionSummary,
    StageAttemptSummary,
)
from aether.domain.statuses import RunStatus, StageStatus
from aether.services.sample_fixture import generate_sample_fixture_bundle
from aether.storage.db import db_session
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import CatalogRepository, ProjectRepository
from aether.workflow.full_pipeline import FULL_WORKFLOW_VERSION
from aether.workflow.vertical_slice import WORKFLOW_VERSION

_WINDOWS_RESERVED_STEMS = WINDOWS_RESERVED_STEMS


def _atomic_write_bytes(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)


class RunService:
    """Shared service for research runs, inputs, approvals, and evidence/section queries."""

    def __init__(self, settings: Settings, *, repo_root: Path | None = None) -> None:
        self.settings = settings
        self.repo_root = (repo_root or Path.cwd()).resolve()
        self.data_root = settings.resolved_data_root(self.repo_root)
        self.catalog = CatalogRepository(self.data_root / "catalog.sqlite")

    def _resolve_project(self, project_id_or_slug: str) -> tuple[str, Path, ProjectRepository]:
        row = self.catalog.get_project(project_id_or_slug)
        project_id = str(row["project_id"])
        project_root = Path(str(row["root"]))
        repo = ProjectRepository(project_root / "database" / "research.sqlite", project_id=project_id)
        repo.ensure_ready()
        return project_id, project_root, repo

    def setup_sample_workspace(self, project_id_or_slug: str) -> SampleSetupResponse:
        project_id, project_root, _repo = self._resolve_project(project_id_or_slug)
        bundle = generate_sample_fixture_bundle()
        pdf_rel = f"sources/{bundle.pdf_filename}"
        csv_rel = f"original_work/{bundle.csv_filename}"
        pdf_dst = safe_resolve_under(project_root, pdf_rel)
        csv_dst = safe_resolve_under(project_root, csv_rel)
        manifest_dst = safe_resolve_under(project_root, "sources/sample_manifest.json")

        _atomic_write_bytes(pdf_dst, bundle.pdf_bytes)
        _atomic_write_bytes(csv_dst, bundle.csv_bytes)
        _atomic_write_bytes(manifest_dst, bundle.metadata_json.encode("utf-8"))

        return SampleSetupResponse(
            project_id=project_id,
            label=bundle.label,
            pdf_relative_path=pdf_rel,
            csv_relative_path=csv_rel,
            pdf_sha256=sha256_bytes(bundle.pdf_bytes),
            csv_sha256=sha256_bytes(bundle.csv_bytes),
        )

    def save_input_file(
        self,
        project_id_or_slug: str,
        *,
        kind: str,
        filename: str,
        stream: BinaryIO,
    ) -> dict[str, Any]:
        project_id, project_root, _repo = self._resolve_project(project_id_or_slug)
        safe_name = Path(filename).name
        stem_lower = Path(safe_name).stem.lower()
        if (
            not safe_name
            or safe_name.startswith(".")
            or any(c in safe_name for c in ("/", "\\", ":", "*", "?", '"', "<", ">", "|", "\x00"))
            or stem_lower in _WINDOWS_RESERVED_STEMS
        ):
            raise ValidationError("Invalid upload filename", code="invalid_filename")

        chunks: list[bytes] = []
        total = 0
        max_bytes = self.settings.max_pdf_bytes
        while True:
            blk = stream.read(1024 * 64)
            if not blk:
                break
            total += len(blk)
            if total > max_bytes:
                raise ValidationError(f"Uploaded file exceeds max size ({max_bytes} bytes)", code="upload_too_large")
            chunks.append(blk)
        raw = b"".join(chunks)

        if kind == "source_pdf":
            if not safe_name.lower().endswith(".pdf") or b"%PDF-" not in raw[:1024]:
                raise ValidationError("Uploaded source must be a valid PDF file", code="invalid_pdf")
            rel = f"sources/{safe_name}"
        elif kind == "original_csv":
            if not safe_name.lower().endswith(".csv") or b"\x00" in raw:
                raise ValidationError("Uploaded dataset must be a clean UTF-8 CSV file", code="invalid_csv")
            try:
                raw.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValidationError("Uploaded CSV must be valid UTF-8 text", code="invalid_csv") from exc
            rel = f"original_work/{safe_name}"
        else:
            raise ValidationError(f"Unsupported input kind '{kind}'", code="invalid_input_kind")

        dst = safe_resolve_under(project_root, rel)
        _atomic_write_bytes(dst, raw)
        return {
            "project_id": project_id,
            "kind": kind,
            "relative_path": rel,
            "sha256": sha256_bytes(raw),
            "bytes": total,
        }

    def enqueue_run(
        self,
        project_id_or_slug: str,
        *,
        idempotency_key: str | None = None,
        use_docling: bool = False,
        simulate_quota_hold: bool = False,
        pipeline_mode: str = "vertical_slice",
        discover_online: bool = False,
    ) -> RunSummary:
        if pipeline_mode not in {"vertical_slice", "full"}:
            raise ValidationError(f"Unsupported pipeline_mode '{pipeline_mode}'", code="invalid_pipeline_mode")
        wf_version = FULL_WORKFLOW_VERSION if pipeline_mode == "full" else WORKFLOW_VERSION
        job_kind = "run_full_paper" if pipeline_mode == "full" else "run_vertical_slice"
        project_id, project_root, repo = self._resolve_project(project_id_or_slug)
        if idempotency_key:
            existing_job = None
            with db_session(self.catalog.db_path) as conn:
                row = conn.execute(
                    "SELECT * FROM jobs WHERE project_id = ? AND kind = ? AND idempotency_key = ?",
                    (project_id, job_kind, idempotency_key),
                ).fetchone()
                if row is not None:
                    existing_job = dict(row)
            if existing_job and existing_job.get("run_id"):
                return self._row_to_run_summary(repo.get_run(str(existing_job["run_id"])))

        cfg = load_project_config(project_root / "project.yaml")
        run_id = new_uuid()
        thread_id = f"thread-{run_id}"
        pol_id = repo.get_active_policy_version_id()
        run_row = repo.create_run(
            run_id=run_id,
            thread_id=thread_id,
            config_hash=cfg.config_hash(),
            workflow_version=wf_version,
            policy_version_id=pol_id,
        )
        self.catalog.enqueue_job(
            project_id=project_id,
            kind=job_kind,
            payload={
                "pipeline_mode": pipeline_mode,
                "use_docling": use_docling,
                "simulate_quota_hold": simulate_quota_hold,
                "discover_online": discover_online,
            },
            run_id=run_id,
            idempotency_key=idempotency_key or run_id,
        )
        return self._row_to_run_summary(run_row)

    def list_runs(self, project_id_or_slug: str, *, limit: int = 20) -> list[RunSummary]:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        return [self._row_to_run_summary(r) for r in repo.list_runs(limit=limit)]

    def get_run_detail(self, project_id_or_slug: str, run_id: str) -> RunDetailResponse:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        run_row = repo.get_run(run_id)
        run_summary = self._row_to_run_summary(run_row)
        raw_attempts = repo.list_stage_attempts(run_id)
        attempts: list[StageAttemptSummary] = []
        for idx, att in enumerate(raw_attempts):
            st = StageStatus(str(att["status"]))
            ui_st = st.value
            # Project waiting_approval / waiting_quota onto latest matching active stage DTO only (D013)
            is_last = idx == len(raw_attempts) - 1
            if is_last and str(att["stage_id"]) == run_summary.active_stage:
                if run_summary.status == RunStatus.WAITING_APPROVAL:
                    ui_st = "waiting_approval"
                elif run_summary.status == RunStatus.WAITING_QUOTA and st == StageStatus.RETRYABLE:
                    ui_st = "waiting_quota"
            attempts.append(
                StageAttemptSummary(
                    attempt_id=str(att["attempt_id"]),
                    run_id=str(att["run_id"]),
                    stage_id=str(att["stage_id"]),
                    input_fingerprint=str(att["input_fingerprint"]),
                    attempt_no=int(att["attempt_no"]),
                    status=st,
                    ui_status=ui_st,
                    started_at=datetime.fromisoformat(str(att["started_at"]).replace("Z", "+00:00")),
                    ended_at=(
                        datetime.fromisoformat(str(att["ended_at"]).replace("Z", "+00:00"))
                        if att["ended_at"] is not None
                        else None
                    ),
                    output_manifest_id=str(att["output_manifest_id"]) if att["output_manifest_id"] else None,
                    error=json.loads(str(att["error_json"])) if att["error_json"] else None,
                )
            )
        approvals = tuple(repo.list_approvals(run_id))
        ev_count = len(repo.list_evidence(limit=500))
        res_count = len(repo.list_experiment_results(limit=500))
        sec_count = len(repo.list_sections())
        recent_events = tuple(repo.list_events(run_id, after_seq=0, limit=100))
        return RunDetailResponse(
            run=run_summary,
            stage_attempts=tuple(attempts),
            approvals=approvals,
            evidence_count=ev_count,
            experiment_result_count=res_count,
            section_count=sec_count,
            recent_events=recent_events,
        )

    def pause_run(self, project_id_or_slug: str, run_id: str) -> RunSummary:
        project_id, _root, repo = self._resolve_project(project_id_or_slug)
        cur = repo.get_run(run_id)
        if cur["status"] in {RunStatus.COMPLETED_VERIFIED.value, RunStatus.CANCELLED.value, RunStatus.FAILED.value}:
            raise InvalidStateTransitionError(f"Cannot pause terminal run in state '{cur['status']}'")
        self.catalog.request_cancel_for_run(project_id=project_id, run_id=run_id)
        updated = repo.update_run_status(
            run_id=run_id,
            status=RunStatus.PAUSED,
            active_stage=cur["active_stage"],
            dedupe_key=f"run:{run_id}:paused:{utc_now_iso()}",
        )
        return self._row_to_run_summary(updated)

    def cancel_run(self, project_id_or_slug: str, run_id: str) -> RunSummary:
        project_id, _root, repo = self._resolve_project(project_id_or_slug)
        cur = repo.get_run(run_id)
        if cur["status"] in {RunStatus.COMPLETED_VERIFIED.value, RunStatus.CANCELLED.value}:
            raise InvalidStateTransitionError(f"Run is already terminal '{cur['status']}'")
        self.catalog.request_cancel_for_run(project_id=project_id, run_id=run_id)
        updated = repo.update_run_status(
            run_id=run_id,
            status=RunStatus.CANCELLED,
            active_stage=cur["active_stage"],
            error_code="user_cancelled",
            dedupe_key=f"run:{run_id}:cancelled_user:{utc_now_iso()}",
        )
        return self._row_to_run_summary(updated)

    def resume_run(self, project_id_or_slug: str, run_id: str) -> RunSummary:
        project_id, _root, repo = self._resolve_project(project_id_or_slug)
        cur = repo.get_run(run_id)
        status_val = str(cur["status"])
        if status_val not in {
            RunStatus.PAUSED.value,
            RunStatus.WAITING_QUOTA.value,
            RunStatus.FAILED.value,
        }:
            raise InvalidStateTransitionError(
                f"Run in state '{status_val}' cannot be resumed directly (use /approvals if waiting_approval)."
            )
        payload: dict[str, Any]
        if status_val == RunStatus.WAITING_QUOTA.value:
            payload = {"resume_payload": {"action": "retry"}, "simulate_quota_hold": False}
        else:
            payload = {"retry_checkpoint": True, "simulate_quota_hold": False}
        self.catalog.enqueue_job(
            project_id=project_id,
            kind="resume_vertical_slice",
            payload=payload,
            run_id=run_id,
            idempotency_key=f"resume:{run_id}:{new_uuid()}",
        )
        updated = repo.update_run_status(
            run_id=run_id,
            status=RunStatus.QUEUED,
            active_stage=cur["active_stage"],
            dedupe_key=f"run:{run_id}:requeued:{utc_now_iso()}",
        )
        return self._row_to_run_summary(updated)

    def decide_approval(
        self,
        project_id_or_slug: str,
        *,
        run_id: str,
        approval_id: str,
        decision: str,
        expected_target_hash: str,
        note: str | None = None,
    ) -> ApprovalRecord:
        project_id, _root, repo = self._resolve_project(project_id_or_slug)
        record = repo.decide_approval(
            run_id=run_id,
            approval_id=approval_id,
            decision=decision,
            expected_target_hash=expected_target_hash,
            note=note,
        )
        # Queue worker resume so LangGraph completes gate_approval -> END cleanly
        self.catalog.enqueue_job(
            project_id=project_id,
            kind="resume_approval",
            payload={"resume_payload": {"approval_id": approval_id, "decision": decision}},
            run_id=run_id,
            idempotency_key=f"approval:{approval_id}:{decision}",
        )
        return record

    def list_approvals(self, project_id_or_slug: str, run_id: str) -> list[ApprovalRecord]:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        repo.get_run(run_id)
        return repo.list_approvals(run_id)

    def list_events(
        self, project_id_or_slug: str, run_id: str, *, after_seq: int = 0, limit: int = 100
    ) -> list[Any]:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        repo.get_run(run_id)
        return repo.list_events(run_id, after_seq=after_seq, limit=limit)

    def list_evidence(self, project_id_or_slug: str, *, limit: int = 100) -> list[EvidenceSummary]:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        rows = repo.list_evidence(limit=limit)
        return [
            EvidenceSummary(
                evidence_id=str(r["evidence_id"]),
                chunk_id=str(r["chunk_id"]),
                source_id=str(r["source_id"]),
                source_hash=str(r["source_hash"]),
                start_offset=int(r["start_offset"]),
                end_offset=int(r["end_offset"]),
                exact_text=str(r["exact_text"]),
                relation=str(r["relation"]),  # type: ignore[arg-type]
                locator=json.loads(str(r["locator_json"])),
                status=str(r["status"]),
            )
            for r in rows
        ]

    def list_experiments(self, project_id_or_slug: str, *, limit: int = 100) -> list[ExperimentResultSummary]:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        rows = repo.list_experiment_results(limit=limit)
        return [
            ExperimentResultSummary(
                result_id=str(r["result_id"]),
                experiment_id=str(r["experiment_id"]),
                recipe_id=str(r["recipe_id"]),
                dataset_manifest_hash=str(r["dataset_manifest_hash"]),
                recipe_hash=str(r["recipe_hash"]),
                metric=str(r["metric"]),
                value=json.loads(str(r["value_json"])),
                units=str(r["units"]),
                uncertainty=json.loads(str(r["uncertainty_json"])) if r["uncertainty_json"] else None,
                limitations=json.loads(str(r["limitations_json"])),
                created_at=datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00")),
            )
            for r in rows
        ]

    def list_sections(self, project_id_or_slug: str) -> list[SectionSummary]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        rows = repo.list_sections()
        items: list[SectionSummary] = []
        for r in rows:
            md = ""
            if r.get("ast_relative_path"):
                ast_path = safe_resolve_under(project_root, str(r["ast_relative_path"]))
                if ast_path.is_file():
                    md = str(json.loads(ast_path.read_text(encoding="utf-8")).get("rendered_markdown", ""))
            items.append(
                SectionSummary(
                    section_id=str(r["section_id"]),
                    kind=str(r["kind"]),
                    current_revision_id=str(r["current_revision_id"]) if r["current_revision_id"] else None,
                    display_order=int(r["display_order"]),
                    status=str(r["status"]),
                    content_hash=str(r["content_hash"]) if r["content_hash"] else None,
                    author_kind=str(r["author_kind"]) if r["author_kind"] else None,
                    markdown=md,
                    claim_count=int(r["claim_count"] or 0),
                )
            )
        return items

    def _row_to_run_summary(self, row: dict[str, Any]) -> RunSummary:
        return RunSummary(
            run_id=str(row["run_id"]),
            thread_id=str(row["thread_id"]),
            project_id=str(row["project_id"]),
            run_kind=row["run_kind"],
            status=RunStatus(str(row["status"])),
            freshness=row["freshness"],
            active_stage=str(row["active_stage"]) if row["active_stage"] else None,
            config_hash=str(row["config_hash"]),
            workflow_version=str(row["workflow_version"]),
            created_at=datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00")),
            updated_at=datetime.fromisoformat(str(row["updated_at"]).replace("Z", "+00:00")),
            error_code=str(row["error_code"]) if row["error_code"] else None,
            last_event_seq=int(row.get("last_event_seq", 0)),
        )
