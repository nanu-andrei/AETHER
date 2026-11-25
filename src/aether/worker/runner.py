"""Single-owner OS-locked worker consuming catalog jobs and running LangGraph checkpoints."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from aether.config.settings import Settings
from aether.domain.ids import new_uuid, utc_now_iso
from aether.domain.statuses import RunStatus
from aether.storage.locks import acquire_process_lock
from aether.storage.repositories import CatalogRepository, ProjectRepository
from aether.workflow.full_pipeline import FULL_WORKFLOW_VERSION, execute_full_paper_pipeline
from aether.workflow.vertical_slice import execute_vertical_slice


class WorkerRunner:
    """Single-owner durable worker holding worker.lock while leasing catalog jobs."""

    def __init__(
        self,
        settings: Settings,
        *,
        repo_root: Path | None = None,
        worker_id: str | None = None,
        lease_seconds: int = 30,
        heartbeat_interval: float = 5.0,
    ) -> None:
        self.settings = settings
        self.repo_root = (repo_root or Path.cwd()).resolve()
        self.data_root = settings.resolved_data_root(self.repo_root)
        self.catalog = CatalogRepository(self.data_root / "catalog.sqlite")
        self.worker_id = worker_id or f"worker-{os.getpid()}-{new_uuid()[:8]}"
        self.lease_seconds = lease_seconds
        self.heartbeat_interval = heartbeat_interval

    @property
    def lock_path(self) -> Path:
        return self.data_root / ".runtime" / "worker.lock"

    def process_next_job(self) -> dict[str, Any] | None:
        """Attempt to claim and execute the next eligible job inside an existing worker lock."""
        self.catalog.ensure_ready()
        self.catalog.record_worker_heartbeat(self.worker_id)
        job = self.catalog.claim_next_job(worker_id=self.worker_id, lease_seconds=self.lease_seconds)
        if job is None:
            return None

        job_id = str(job["job_id"])
        project_id = str(job["project_id"])
        run_id = str(job["run_id"] or "")
        payload = json.loads(str(job["payload_json"]))
        self.catalog.mark_job_running(job_id=job_id, worker_id=self.worker_id, lease_seconds=self.lease_seconds)

        proj_row = self.catalog.get_project(project_id)
        project_root = Path(str(proj_row["root"]))
        proj_repo = ProjectRepository(project_root / "database" / "research.sqlite", project_id=project_id)
        proj_repo.update_run_status(
            run_id=run_id,
            status=RunStatus.RUNNING,
            active_stage=None,
            dedupe_key=f"run:{run_id}:running:job-{job_id}-att-{job['attempts']}",
        )

        stop_hb = threading.Event()

        def _hb_loop() -> None:
            while not stop_hb.wait(self.heartbeat_interval):
                try:
                    self.catalog.record_worker_heartbeat(self.worker_id)
                    self.catalog.heartbeat_job(
                        job_id=job_id,
                        worker_id=self.worker_id,
                        lease_seconds=self.lease_seconds,
                    )
                except Exception:
                    break

        hb_thread = threading.Thread(target=_hb_loop, name=f"aether-hb-{job_id[:8]}", daemon=True)
        hb_thread.start()

        try:
            resume_payload = payload.get("resume_payload")
            retry_cp = bool(payload.get("retry_checkpoint", False)) or int(job.get("attempts", 1)) > 1
            run_meta = proj_repo.get_run(run_id)
            use_full = (
                str(run_meta.get("workflow_version") or "") == FULL_WORKFLOW_VERSION
                or payload.get("pipeline_mode") == "full"
            )
            if use_full:
                result = execute_full_paper_pipeline(
                    project_root=project_root,
                    project_id=project_id,
                    run_id=run_id,
                    settings=self.settings,
                    skills_root=self.repo_root / "skills",
                    use_docling=bool(payload.get("use_docling", False)),
                    simulate_quota_hold=bool(payload.get("simulate_quota_hold", False)),
                    discover_online=bool(payload.get("discover_online", False)),
                    resume_payload=resume_payload,
                    retry_checkpoint=(resume_payload is None and retry_cp),
                    is_cancelled=lambda: self.catalog.is_job_cancel_requested(job_id),
                )
            else:
                result = execute_vertical_slice(
                    project_root=project_root,
                    project_id=project_id,
                    run_id=run_id,
                    settings=self.settings,
                    skills_root=self.repo_root / "skills",
                    use_docling=bool(payload.get("use_docling", False)),
                    simulate_quota_hold=bool(payload.get("simulate_quota_hold", False)),
                    resume_payload=resume_payload,
                    retry_checkpoint=(resume_payload is None and retry_cp),
                    is_cancelled=lambda: self.catalog.is_job_cancel_requested(job_id),
                )
            run_after = proj_repo.get_run(run_id)
            run_status = str(run_after["status"])
            if run_status == RunStatus.CANCELLED.value:
                self.catalog.finish_job(job_id=job_id, worker_id=self.worker_id, final_state="cancelled")
            elif run_status == RunStatus.FAILED.value:
                self.catalog.finish_job(job_id=job_id, worker_id=self.worker_id, final_state="failed")
            else:
                # Completed, paused, waiting_approval, and waiting_quota release the job slot cleanly.
                self.catalog.finish_job(job_id=job_id, worker_id=self.worker_id, final_state="completed")
            return {
                "job_id": job_id,
                "run_id": run_id,
                "run_status": run_status,
                "interrupted": "__interrupt__" in result,
                "finished_at": utc_now_iso(),
            }
        except Exception as exc:
            self.catalog.finish_job(job_id=job_id, worker_id=self.worker_id, final_state="failed")
            proj_repo.update_run_status(
                run_id=run_id,
                status=RunStatus.FAILED,
                error_code="worker_exception",
                event_payload={"detail": str(exc)[:300]},
                dedupe_key=f"run:{run_id}:worker_failed:{job_id}",
            )
            raise
        finally:
            stop_hb.set()
            hb_thread.join(timeout=2.0)

    def run_once(self) -> dict[str, Any] | None:
        """Acquire exclusive worker lock and execute at most one queued/stale job."""
        self.data_root.mkdir(parents=True, exist_ok=True)
        with acquire_process_lock(self.lock_path, timeout_seconds=0.5):
            return self.process_next_job()

    def run_forever(
        self,
        *,
        stop_event: threading.Event | None = None,
        poll_interval: float = 0.5,
    ) -> None:
        """Hold exclusive worker lock and continuously drain queued jobs until stop_event is set."""
        self.data_root.mkdir(parents=True, exist_ok=True)
        stopper = stop_event or threading.Event()
        with acquire_process_lock(self.lock_path, timeout_seconds=1.0):
            self.catalog.ensure_ready()
            self.catalog.reclaim_orphaned_jobs(active_worker_id=self.worker_id)
            self.catalog.record_worker_heartbeat(self.worker_id)
            while not stopper.is_set():
                handled = self.process_next_job()
                if handled is None:
                    self.catalog.record_worker_heartbeat(self.worker_id)
                    stopper.wait(timeout=poll_interval)
                else:
                    time.sleep(0.05)
