"""Canonical SQLite repositories for catalog.sqlite and per-project research.sqlite."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from aether.domain.errors import ConflictError, NotFoundError, StaleApprovalError, ValidationError
from aether.domain.ids import (
    new_uuid,
    sha256_bytes,
    sha256_json,
    utc_now,
    utc_now_iso,
    validate_slug,
)
from aether.domain.schemas import (
    ApprovalRecord,
    ArtifactRecord,
    DomainEvent,
    EvidenceRecord,
    PaperLocationSummary,
    PaperRecordSummary,
    PaperVersionSummary,
    SourceSummary,
)
from aether.domain.statuses import ApprovalKind, RunStatus, StageStatus
from aether.storage.db import apply_migrations, db_session
from aether.storage.migrations import CATALOG_MIGRATIONS, RESEARCH_MIGRATIONS
from aether.storage.paths import safe_resolve_under


class CatalogRepository:
    """Thread-safe repository over catalog.sqlite (opens short-lived per-op connections)."""

    def __init__(self, catalog_db_path: Path) -> None:
        self.db_path = catalog_db_path

    def ensure_ready(self) -> list[int]:
        return apply_migrations(self.db_path, CATALOG_MIGRATIONS)

    def get_or_create_instance_id(self) -> str:
        with db_session(self.db_path, immediate=True) as conn:
            row = conn.execute(
                "SELECT value FROM instance_metadata WHERE key = 'instance_id'"
            ).fetchone()
            if row is not None:
                return str(row["value"])
            instance_id = new_uuid()
            conn.execute(
                "INSERT INTO instance_metadata(key, value, updated_at) VALUES (?, ?, ?)",
                ("instance_id", instance_id, utc_now_iso()),
            )
            return instance_id

    def set_metadata(self, key: str, value: str) -> None:
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO instance_metadata(key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, value, utc_now_iso()),
            )

    def get_metadata(self, key: str) -> str | None:
        with db_session(self.db_path) as conn:
            row = conn.execute("SELECT value FROM instance_metadata WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row is not None else None

    def create_project(
        self,
        *,
        project_id: str,
        slug: str,
        root: str,
        display_name: str,
    ) -> dict[str, Any]:
        validate_slug(slug)
        now = utc_now_iso()
        try:
            with db_session(self.db_path, immediate=True) as conn:
                conn.execute(
                    """
                    INSERT INTO projects(project_id, slug, root, display_name, created_at, archived_at)
                    VALUES (?, ?, ?, ?, ?, NULL)
                    """,
                    (project_id, slug, root, display_name, now),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(f"Project with slug '{slug}' or ID '{project_id}' already exists") from exc
        return {
            "project_id": project_id,
            "slug": slug,
            "root": root,
            "display_name": display_name,
            "created_at": now,
            "archived_at": None,
        }

    def list_projects(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT project_id, slug, root, display_name, created_at, archived_at
                FROM projects
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_project(self, project_id_or_slug: str) -> dict[str, Any]:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT project_id, slug, root, display_name, created_at, archived_at
                FROM projects
                WHERE project_id = ? OR slug = ?
                """,
                (project_id_or_slug, project_id_or_slug),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"Project '{project_id_or_slug}' not found", code="project_not_found")
        return dict(row)

    def create_session(self, *, session_token: str, csrf_token: str, ttl_hours: int = 24) -> dict[str, str]:
        session_id = new_uuid()
        now = utc_now()
        expires = now + timedelta(hours=ttl_hours)
        token_hash = sha256_bytes(session_token.encode("utf-8"))
        csrf_hash = sha256_bytes(csrf_token.encode("utf-8"))
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO ui_sessions(session_id, token_hash, csrf_token_hash, created_at, expires_at, last_seen_at, revoked_at)
                VALUES (?, ?, ?, ?, ?, ?, NULL)
                """,
                (
                    session_id,
                    token_hash,
                    csrf_hash,
                    now.isoformat().replace("+00:00", "Z"),
                    expires.isoformat().replace("+00:00", "Z"),
                    now.isoformat().replace("+00:00", "Z"),
                ),
            )
        return {
            "session_id": session_id,
            "expires_at": expires.isoformat().replace("+00:00", "Z"),
        }

    def validate_session(self, session_token: str) -> dict[str, Any] | None:
        token_hash = sha256_bytes(session_token.encode("utf-8"))
        now_dt = utc_now()
        now_iso = now_dt.isoformat().replace("+00:00", "Z")
        with db_session(self.db_path, immediate=True) as conn:
            row = conn.execute(
                """
                SELECT session_id, csrf_token_hash, expires_at, revoked_at
                FROM ui_sessions
                WHERE token_hash = ?
                """,
                (token_hash,),
            ).fetchone()
            if row is None or row["revoked_at"] is not None:
                return None
            expires_at = datetime.fromisoformat(str(row["expires_at"]).replace("Z", "+00:00"))
            if expires_at <= now_dt:
                return None
            conn.execute(
                "UPDATE ui_sessions SET last_seen_at = ? WHERE session_id = ?",
                (now_iso, row["session_id"]),
            )
            return dict(row)

    def rotate_session_csrf(self, *, session_id: str, new_csrf_token: str) -> dict[str, str]:
        csrf_hash = sha256_bytes(new_csrf_token.encode("utf-8"))
        now_iso = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                "UPDATE ui_sessions SET csrf_token_hash = ?, last_seen_at = ? WHERE session_id = ?",
                (csrf_hash, now_iso, session_id),
            )
            row = conn.execute("SELECT expires_at FROM ui_sessions WHERE session_id = ?", (session_id,)).fetchone()
            assert row is not None
            return {"expires_at": str(row["expires_at"])}

    def enqueue_job(
        self,
        *,
        project_id: str,
        kind: str,
        payload: dict[str, Any],
        run_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        job_id = new_uuid()
        now = utc_now_iso()
        payload_json = json.dumps(payload, sort_keys=True)
        with db_session(self.db_path, immediate=True) as conn:
            if idempotency_key is not None:
                existing = conn.execute(
                    """
                    SELECT * FROM jobs WHERE project_id = ? AND kind = ? AND idempotency_key = ?
                    """,
                    (project_id, kind, idempotency_key),
                ).fetchone()
                if existing is not None:
                    return dict(existing)
            conn.execute(
                """
                INSERT INTO jobs(
                    job_id, project_id, run_id, kind, payload_json, state,
                    lease_owner, lease_until, attempts, cancel_requested,
                    idempotency_key, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, 'queued', NULL, NULL, 0, 0, ?, ?, ?)
                """,
                (job_id, project_id, run_id, kind, payload_json, idempotency_key, now, now),
            )
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
            assert row is not None
            return dict(row)

    def reclaim_orphaned_jobs(self, *, active_worker_id: str) -> int:
        """Re-queue stale claimed/running jobs owned by crashed workers after OS lock re-acquisition."""
        now_iso = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            res = conn.execute(
                """
                UPDATE jobs
                SET state = 'queued',
                    lease_owner = NULL,
                    lease_until = NULL,
                    updated_at = ?
                WHERE state IN ('claimed', 'running')
                  AND (lease_owner IS NULL OR lease_owner != ?)
                  AND cancel_requested = 0
                """,
                (now_iso, active_worker_id),
            )
            return int(res.rowcount or 0)

    def claim_next_job(self, *, worker_id: str, lease_seconds: int = 30) -> dict[str, Any] | None:
        now = utc_now()
        now_iso = now.isoformat().replace("+00:00", "Z")
        lease_until = (now + timedelta(seconds=lease_seconds)).isoformat().replace("+00:00", "Z")
        with db_session(self.db_path, immediate=True) as conn:
            candidate = conn.execute(
                """
                SELECT job_id FROM jobs
                WHERE (state = 'queued' OR (state IN ('claimed', 'running') AND lease_until < ?))
                  AND cancel_requested = 0
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (now_iso,),
            ).fetchone()
            if candidate is None:
                return None
            updated = conn.execute(
                """
                UPDATE jobs
                SET state = 'claimed',
                    lease_owner = ?,
                    lease_until = ?,
                    attempts = attempts + 1,
                    updated_at = ?
                WHERE job_id = ?
                  AND (state = 'queued' OR (state IN ('claimed', 'running') AND lease_until < ?))
                """,
                (worker_id, lease_until, now_iso, candidate["job_id"], now_iso),
            )
            if updated.rowcount != 1:
                return None
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (candidate["job_id"],)).fetchone()
            return dict(row) if row is not None else None

    def heartbeat_job(self, *, job_id: str, worker_id: str, lease_seconds: int = 30) -> bool:
        now = utc_now()
        now_iso = now.isoformat().replace("+00:00", "Z")
        lease_until = (now + timedelta(seconds=lease_seconds)).isoformat().replace("+00:00", "Z")
        with db_session(self.db_path, immediate=True) as conn:
            res = conn.execute(
                """
                UPDATE jobs
                SET lease_until = ?, updated_at = ?
                WHERE job_id = ? AND lease_owner = ? AND state IN ('claimed', 'running')
                """,
                (lease_until, now_iso, job_id, worker_id),
            )
            return res.rowcount == 1

    def record_worker_heartbeat(self, worker_id: str) -> None:
        payload = json.dumps({"worker_id": worker_id, "heartbeat_at": utc_now_iso()})
        self.set_metadata("worker_heartbeat", payload)

    def get_worker_heartbeat(self) -> dict[str, Any] | None:
        raw = self.get_metadata("worker_heartbeat")
        if raw is None:
            return None
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None

    def mark_job_running(self, *, job_id: str, worker_id: str, lease_seconds: int = 30) -> bool:
        now = utc_now()
        now_iso = now.isoformat().replace("+00:00", "Z")
        lease_until = (now + timedelta(seconds=lease_seconds)).isoformat().replace("+00:00", "Z")
        with db_session(self.db_path, immediate=True) as conn:
            res = conn.execute(
                """
                UPDATE jobs
                SET state = 'running', lease_until = ?, updated_at = ?
                WHERE job_id = ? AND lease_owner = ? AND state IN ('claimed', 'running')
                """,
                (lease_until, now_iso, job_id, worker_id),
            )
            return res.rowcount == 1

    def finish_job(
        self,
        *,
        job_id: str,
        worker_id: str,
        final_state: str,
    ) -> bool:
        if final_state not in {"completed", "failed", "cancelled"}:
            raise ValueError(f"Unsupported final job state '{final_state}'")
        now_iso = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            res = conn.execute(
                """
                UPDATE jobs
                SET state = ?, lease_until = NULL, updated_at = ?
                WHERE job_id = ? AND lease_owner = ?
                """,
                (final_state, now_iso, job_id, worker_id),
            )
            return res.rowcount == 1

    def request_cancel_for_run(self, *, project_id: str, run_id: str) -> int:
        now_iso = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            res = conn.execute(
                """
                UPDATE jobs
                SET cancel_requested = 1, updated_at = ?
                WHERE project_id = ? AND run_id = ? AND state IN ('queued', 'claimed', 'running')
                """,
                (now_iso, project_id, run_id),
            )
            return res.rowcount

    def is_job_cancel_requested(self, job_id: str) -> bool:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT cancel_requested FROM jobs WHERE job_id = ?",
                (job_id,),
            ).fetchone()
        return bool(row is not None and int(row["cancel_requested"]) == 1)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with db_session(self.db_path) as conn:
            row = conn.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return dict(row) if row is not None else None


class ProjectRepository:
    """Thread-safe repository over per-project research.sqlite."""

    def __init__(self, research_db_path: Path, *, project_id: str) -> None:
        self.db_path = research_db_path
        self.project_id = project_id

    def ensure_ready(self) -> list[int]:
        return apply_migrations(self.db_path, RESEARCH_MIGRATIONS)

    def register_artifact(self, artifact: ArtifactRecord) -> ArtifactRecord:
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO artifacts(
                    artifact_id, kind, relative_path, sha256, bytes,
                    schema_version, producer_stage, producer_attempt_id, valid, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    artifact.artifact_id,
                    artifact.kind,
                    artifact.relative_path,
                    artifact.sha256,
                    artifact.bytes,
                    artifact.schema_version,
                    artifact.producer_stage,
                    artifact.producer_attempt_id,
                    1 if artifact.valid else 0,
                    artifact.created_at.isoformat().replace("+00:00", "Z"),
                ),
            )
        return artifact

    def append_event(
        self,
        *,
        run_id: str,
        event_type: str,
        payload: dict[str, Any],
        dedupe_key: str,
        stage_id: str | None = None,
    ) -> DomainEvent:
        now = utc_now()
        now_iso = now.isoformat().replace("+00:00", "Z")
        payload_json = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        with db_session(self.db_path, immediate=True) as conn:
            existing = conn.execute(
                "SELECT seq, run_id, type, stage_id, payload_json, created_at, dedupe_key FROM events WHERE dedupe_key = ?",
                (dedupe_key,),
            ).fetchone()
            if existing is not None:
                return self._row_to_event(existing)
            cursor = conn.execute(
                """
                INSERT INTO events(run_id, type, stage_id, payload_json, created_at, dedupe_key)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (run_id, event_type, stage_id, payload_json, now_iso, dedupe_key),
            )
            seq = int(cursor.lastrowid or 0)
        return DomainEvent(
            seq=seq,
            event_id=f"evt-{seq}",
            project_id=self.project_id,
            run_id=run_id,
            type=event_type,
            stage_id=stage_id,
            schema_version=1,
            payload=payload,
            created_at=now,
            dedupe_key=dedupe_key,
        )

    def list_events(self, run_id: str, *, after_seq: int = 0, limit: int = 100) -> list[DomainEvent]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT seq, run_id, type, stage_id, payload_json, created_at, dedupe_key
                FROM events
                WHERE run_id = ? AND seq > ?
                ORDER BY seq ASC
                LIMIT ?
                """,
                (run_id, after_seq, limit),
            ).fetchall()
        return [self._row_to_event(row) for row in rows]

    def get_latest_run(self) -> dict[str, Any] | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT r.*, COALESCE((SELECT MAX(seq) FROM events e WHERE e.run_id = r.run_id), 0) AS last_event_seq
                FROM runs r
                ORDER BY r.created_at DESC
                LIMIT 1
                """
            ).fetchone()
        return dict(row) if row is not None else None

    def _row_to_event(self, row: sqlite3.Row) -> DomainEvent:
        return DomainEvent(
            seq=int(row["seq"]),
            event_id=f"evt-{int(row['seq'])}",
            project_id=self.project_id,
            run_id=str(row["run_id"]),
            type=str(row["type"]),
            stage_id=str(row["stage_id"]) if row["stage_id"] is not None else None,
            schema_version=1,
            payload=json.loads(str(row["payload_json"])),
            created_at=datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00")),
            dedupe_key=str(row["dedupe_key"]),
        )

    def get_active_policy_version_id(self) -> str | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT policy_version_id FROM policy_versions WHERE state = 'active' ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        return str(row["policy_version_id"]) if row is not None else None

    def create_run(
        self,
        *,
        run_id: str,
        thread_id: str,
        config_hash: str,
        workflow_version: str,
        policy_version_id: str | None = None,
        run_kind: str = "initial",
    ) -> dict[str, Any]:
        now_iso = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO runs(
                    run_id, thread_id, project_id, run_kind, base_snapshot_id,
                    revision_request_id, policy_version_id, config_hash, workflow_version,
                    status, freshness, active_stage, created_at, updated_at, error_code
                )
                VALUES (?, ?, ?, ?, NULL, NULL, ?, ?, ?, 'queued', 'fresh', NULL, ?, ?, NULL)
                """,
                (
                    run_id,
                    thread_id,
                    self.project_id,
                    run_kind,
                    policy_version_id,
                    config_hash,
                    workflow_version,
                    now_iso,
                    now_iso,
                ),
            )
            payload_json = json.dumps({"status": "queued", "workflow_version": workflow_version}, sort_keys=True)
            conn.execute(
                """
                INSERT INTO events(run_id, type, stage_id, payload_json, created_at, dedupe_key)
                VALUES (?, 'run.created', NULL, ?, ?, ?)
                """,
                (run_id, payload_json, now_iso, f"run:{run_id}:created"),
            )
            row = conn.execute(
                "SELECT r.*, COALESCE((SELECT MAX(seq) FROM events e WHERE e.run_id = r.run_id), 0) AS last_event_seq FROM runs r WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            assert row is not None
            return dict(row)

    def get_run(self, run_id: str) -> dict[str, Any]:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT r.*, COALESCE((SELECT MAX(seq) FROM events e WHERE e.run_id = r.run_id), 0) AS last_event_seq
                FROM runs r WHERE r.run_id = ?
                """,
                (run_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"Run '{run_id}' not found", code="run_not_found")
        return dict(row)

    def list_runs(self, *, limit: int = 20) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT r.*, COALESCE((SELECT MAX(seq) FROM events e WHERE e.run_id = r.run_id), 0) AS last_event_seq
                FROM runs r
                ORDER BY r.created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_run_status(
        self,
        *,
        run_id: str,
        status: RunStatus,
        active_stage: str | None = None,
        error_code: str | None = None,
        event_type: str = "run.status",
        event_payload: dict[str, Any] | None = None,
        dedupe_key: str | None = None,
    ) -> dict[str, Any]:
        now_iso = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                UPDATE runs
                SET status = ?, active_stage = ?, error_code = ?, updated_at = ?
                WHERE run_id = ?
                """,
                (status.value, active_stage, error_code, now_iso, run_id),
            )
            payload = {"status": status.value, "active_stage": active_stage, **(event_payload or {})}
            dk = dedupe_key or f"run:{run_id}:status:{status.value}:{now_iso}:{new_uuid()[:8]}"
            conn.execute(
                """
                INSERT OR IGNORE INTO events(run_id, type, stage_id, payload_json, created_at, dedupe_key)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (run_id, event_type, active_stage, json.dumps(payload, sort_keys=True), now_iso, dk),
            )
            row = conn.execute(
                "SELECT r.*, COALESCE((SELECT MAX(seq) FROM events e WHERE e.run_id = r.run_id), 0) AS last_event_seq FROM runs r WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            assert row is not None
            return dict(row)

    def get_reusable_stage_attempt(self, *, run_id: str, stage_id: str, input_fingerprint: str) -> dict[str, Any] | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT sa.*, a.relative_path AS manifest_relative_path, a.sha256 AS manifest_sha256
                FROM stage_attempts sa
                LEFT JOIN artifacts a ON a.artifact_id = sa.output_manifest_id
                WHERE sa.run_id = ? AND sa.stage_id = ? AND sa.input_fingerprint = ?
                  AND sa.status = 'succeeded' AND COALESCE(a.valid, 1) = 1
                ORDER BY sa.attempt_no DESC LIMIT 1
                """,
                (run_id, stage_id, input_fingerprint),
            ).fetchone()
        return dict(row) if row is not None else None

    def start_stage_attempt(
        self,
        *,
        run_id: str,
        stage_id: str,
        input_fingerprint: str,
    ) -> dict[str, Any]:
        attempt_id = new_uuid()
        now_iso = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            max_row = conn.execute(
                "SELECT COALESCE(MAX(attempt_no), 0) AS m FROM stage_attempts WHERE run_id = ? AND stage_id = ?",
                (run_id, stage_id),
            ).fetchone()
            attempt_no = int(max_row["m"]) + 1 if max_row is not None else 1
            conn.execute(
                """
                INSERT INTO stage_attempts(
                    attempt_id, run_id, stage_id, input_fingerprint, attempt_no,
                    status, started_at, ended_at, output_manifest_id, error_json
                )
                VALUES (?, ?, ?, ?, ?, 'running', ?, NULL, NULL, NULL)
                """,
                (attempt_id, run_id, stage_id, input_fingerprint, attempt_no, now_iso),
            )
            conn.execute(
                "UPDATE runs SET active_stage = ?, updated_at = ? WHERE run_id = ?",
                (stage_id, now_iso, run_id),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO events(run_id, type, stage_id, payload_json, created_at, dedupe_key)
                VALUES (?, 'stage.started', ?, ?, ?, ?)
                """,
                (
                    run_id,
                    stage_id,
                    json.dumps({"attempt_id": attempt_id, "attempt_no": attempt_no}, sort_keys=True),
                    now_iso,
                    f"stage:{run_id}:{stage_id}:att:{attempt_no}:started",
                ),
            )
        return {"attempt_id": attempt_id, "attempt_no": attempt_no, "started_at": now_iso}

    def finish_stage_attempt(
        self,
        *,
        attempt_id: str,
        run_id: str,
        stage_id: str,
        attempt_no: int,
        status: StageStatus,
        output_manifest_id: str | None = None,
        error: dict[str, Any] | None = None,
        summary_payload: dict[str, Any] | None = None,
    ) -> None:
        now_iso = utc_now_iso()
        event_type = "stage.completed" if status == StageStatus.SUCCEEDED else "stage.failed"
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                UPDATE stage_attempts
                SET status = ?, ended_at = ?, output_manifest_id = ?, error_json = ?
                WHERE attempt_id = ?
                """,
                (
                    status.value,
                    now_iso,
                    output_manifest_id,
                    json.dumps(error, sort_keys=True) if error else None,
                    attempt_id,
                ),
            )
            payload = {
                "attempt_id": attempt_id,
                "attempt_no": attempt_no,
                "status": status.value,
                "output_manifest_id": output_manifest_id,
                **(summary_payload or {}),
            }
            conn.execute(
                """
                INSERT OR IGNORE INTO events(run_id, type, stage_id, payload_json, created_at, dedupe_key)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    event_type,
                    stage_id,
                    json.dumps(payload, sort_keys=True),
                    now_iso,
                    f"stage:{run_id}:{stage_id}:att:{attempt_no}:finished:{status.value}",
                ),
            )

    def list_stage_attempts(self, run_id: str) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM stage_attempts
                WHERE run_id = ?
                ORDER BY started_at ASC, attempt_no ASC
                """,
                (run_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_artifact(self, artifact_id: str) -> dict[str, Any]:
        with db_session(self.db_path) as conn:
            row = conn.execute("SELECT * FROM artifacts WHERE artifact_id = ?", (artifact_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Artifact '{artifact_id}' not found", code="artifact_not_found")
        return dict(row)

    def add_artifact_dependency(self, *, artifact_id: str, upstream_artifact_id: str) -> None:
        if artifact_id == upstream_artifact_id:
            return
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO artifact_dependencies(artifact_id, upstream_artifact_id)
                VALUES (?, ?)
                """,
                (artifact_id, upstream_artifact_id),
            )

    def register_source_file(
        self,
        *,
        artifact: ArtifactRecord,
        source_type: str,
        access_status: str,
        origin: str,
        license_name: str | None,
        paper_id: str | None = None,
        version_id: str | None = None,
    ) -> dict[str, Any]:
        with db_session(self.db_path, immediate=True) as conn:
            existing = conn.execute(
                "SELECT * FROM sources WHERE source_type = ? AND sha256 = ?",
                (source_type, artifact.sha256),
            ).fetchone()
            if existing is not None:
                if paper_id is not None and existing["paper_id"] is None:
                    conn.execute(
                        """
                        UPDATE sources
                        SET paper_id = ?, version_id = COALESCE(?, version_id), access_status = ?
                        WHERE source_id = ?
                        """,
                        (paper_id, version_id, access_status, str(existing["source_id"])),
                    )
                    updated = conn.execute(
                        "SELECT * FROM sources WHERE source_id = ?",
                        (str(existing["source_id"]),),
                    ).fetchone()
                    assert updated is not None
                    return dict(updated)
                if paper_id is not None and existing["paper_id"] not in {None, paper_id}:
                    raise ConflictError(
                        "Identical PDF content is already registered to a different paper in this project.",
                        code="duplicate_source_sha256",
                    )
                return dict(existing)

            conn.execute(
                """
                INSERT INTO artifacts(
                    artifact_id, kind, relative_path, sha256, bytes,
                    schema_version, producer_stage, producer_attempt_id, valid, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    artifact.artifact_id,
                    artifact.kind,
                    artifact.relative_path,
                    artifact.sha256,
                    artifact.bytes,
                    artifact.schema_version,
                    artifact.producer_stage,
                    artifact.producer_attempt_id,
                    1 if artifact.valid else 0,
                    artifact.created_at.isoformat().replace("+00:00", "Z"),
                ),
            )
            source_id = new_uuid()
            conn.execute(
                """
                INSERT INTO sources(
                    source_id, paper_id, version_id, artifact_id, source_type,
                    sha256, access_status, origin, license
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_id,
                    paper_id,
                    version_id,
                    artifact.artifact_id,
                    source_type,
                    artifact.sha256,
                    access_status,
                    origin,
                    license_name,
                ),
            )
            row = conn.execute("SELECT * FROM sources WHERE source_id = ?", (source_id,)).fetchone()
            assert row is not None
            return dict(row)

    def get_source(self, source_id: str) -> SourceSummary:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT s.*, a.relative_path, a.bytes, a.created_at
                FROM sources s
                JOIN artifacts a ON a.artifact_id = s.artifact_id
                WHERE s.source_id = ?
                """,
                (source_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"Source '{source_id}' not found", code="source_not_found")
        return SourceSummary(
            source_id=str(row["source_id"]),
            paper_id=str(row["paper_id"]) if row["paper_id"] is not None else None,
            version_id=str(row["version_id"]) if row["version_id"] is not None else None,
            artifact_id=str(row["artifact_id"]),
            source_type=str(row["source_type"]),
            sha256=str(row["sha256"]),
            access_status=str(row["access_status"]),
            origin=str(row["origin"]),
            license=str(row["license"]) if row["license"] is not None else None,
            relative_path=str(row["relative_path"]),
            bytes=int(row["bytes"]),
            created_at=datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00")),
        )

    def list_sources(self, *, source_type: str | None = None) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            if source_type is not None:
                rows = conn.execute(
                    """
                    SELECT s.*, a.relative_path, a.bytes, a.created_at
                    FROM sources s
                    JOIN artifacts a ON a.artifact_id = s.artifact_id
                    WHERE s.source_type = ?
                    ORDER BY a.created_at ASC
                    """,
                    (source_type,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT s.*, a.relative_path, a.bytes, a.created_at
                    FROM sources s
                    JOIN artifacts a ON a.artifact_id = s.artifact_id
                    ORDER BY a.created_at ASC
                    """
                ).fetchall()
        return [dict(r) for r in rows]

    def record_evidence_batch(self, items: list[EvidenceRecord]) -> list[str]:
        ids: list[str] = []
        with db_session(self.db_path, immediate=True) as conn:
            for ev in items:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO evidence(
                        evidence_id, chunk_id, source_id, source_hash,
                        start_offset, end_offset, exact_text, relation, locator_json, status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ev.evidence_id,
                        ev.chunk_id,
                        ev.locator.source_id,
                        ev.locator.source_hash,
                        ev.locator.start,
                        ev.locator.end,
                        ev.exact_text,
                        ev.relation,
                        json.dumps(ev.locator.model_dump(mode="json"), sort_keys=True),
                        ev.status,
                    ),
                )
                ids.append(ev.evidence_id)
        return ids

    def list_evidence(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM evidence ORDER BY rowid ASC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def record_experiment_and_results(
        self,
        *,
        recipe_id: str,
        dataset_manifest_hash: str,
        recipe_hash: str,
        params: dict[str, Any],
        environment: dict[str, str],
        metrics: list[dict[str, Any]],
    ) -> tuple[str, list[str]]:
        experiment_id = new_uuid()
        now_iso = utc_now_iso()
        result_ids: list[str] = []
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO experiments(
                    experiment_id, recipe_id, dataset_manifest_hash, recipe_hash,
                    params_json, environment_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experiment_id,
                    recipe_id,
                    dataset_manifest_hash,
                    recipe_hash,
                    json.dumps(params, sort_keys=True),
                    json.dumps(environment, sort_keys=True),
                    now_iso,
                ),
            )
            for item in metrics:
                res_id = new_uuid()
                conn.execute(
                    """
                    INSERT INTO results(
                        result_id, experiment_id, metric, value_json, units,
                        uncertainty_json, limitations_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        res_id,
                        experiment_id,
                        str(item["metric"]),
                        json.dumps(item["value"]),
                        str(item["units"]),
                        json.dumps(item["uncertainty"]) if item.get("uncertainty") is not None else None,
                        json.dumps(item.get("limitations", [])),
                    ),
                )
                result_ids.append(res_id)
        return experiment_id, result_ids

    def list_experiment_results(self, *, limit: int = 100) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT r.*, e.recipe_id, e.dataset_manifest_hash, e.recipe_hash, e.created_at
                FROM results r
                JOIN experiments e ON e.experiment_id = r.experiment_id
                ORDER BY e.created_at DESC, r.rowid ASC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def record_section_revision_with_claims(
        self,
        *,
        section_id: str,
        kind: str,
        display_order: int,
        ast_artifact_id: str,
        content_hash: str,
        author_kind: str,
        claims: list[dict[str, Any]],
        expected_revision_id: str | None = None,
        check_concurrency: bool = False,
        section_status: str = "verified_slice",
    ) -> str:
        revision_id = new_uuid()
        now_iso = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            existing = conn.execute(
                "SELECT current_revision_id FROM sections WHERE section_id = ?",
                (section_id,),
            ).fetchone()
            parent_rev = str(existing["current_revision_id"]) if existing and existing["current_revision_id"] else None
            if check_concurrency and expected_revision_id != parent_rev:
                raise ConflictError(
                    f"Section '{section_id}' was updated concurrently (expected '{expected_revision_id}', current '{parent_rev}').",
                    code="revision_conflict",
                )
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO sections(section_id, kind, current_revision_id, display_order, status)
                    VALUES (?, ?, NULL, ?, 'draft')
                    """,
                    (section_id, kind, display_order),
                )
            conn.execute(
                """
                INSERT INTO section_revisions(
                    revision_id, section_id, parent_revision_id, ast_artifact_id,
                    content_hash, author_kind, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (revision_id, section_id, parent_rev, ast_artifact_id, content_hash, author_kind, now_iso),
            )
            conn.execute(
                "UPDATE sections SET current_revision_id = ?, display_order = ?, status = ? WHERE section_id = ?",
                (revision_id, display_order, section_status, section_id),
            )
            # Invalidate active final_manuscript approvals and mark open review issues stale whenever content changes
            conn.execute(
                """
                UPDATE approvals
                SET status = 'stale'
                WHERE kind = 'final_manuscript' AND status IN ('pending', 'approved')
                """
            )
            conn.execute(
                """
                UPDATE review_issues
                SET status = 'stale'
                WHERE status = 'open'
                """
            )
            for claim in claims:
                claim_id = str(claim.get("claim_id") or new_uuid())
                conn.execute(
                    """
                    INSERT INTO claims(
                        claim_id, revision_id, section_id, text, type,
                        verification_state, rationale, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        claim_id,
                        revision_id,
                        section_id,
                        str(claim["text"]),
                        str(claim["type"]),
                        str(claim["verification_state"]),
                        claim.get("rationale"),
                        now_iso,
                    ),
                )
                for ev_id, rel in claim.get("evidence_links", []):
                    conn.execute(
                        "INSERT OR IGNORE INTO claim_evidence(claim_id, evidence_id, relation) VALUES (?, ?, ?)",
                        (claim_id, ev_id, rel),
                    )
                for res_id in claim.get("result_links", []):
                    conn.execute(
                        "INSERT OR IGNORE INTO claim_results(claim_id, result_id) VALUES (?, ?)",
                        (claim_id, res_id),
                    )
        return revision_id

    def list_sections(self) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT s.section_id, s.kind, s.current_revision_id, s.display_order, s.status,
                       sr.parent_revision_id, sr.ast_artifact_id, sr.content_hash, sr.author_kind, sr.created_at,
                       a.relative_path AS ast_relative_path,
                       (SELECT COUNT(*) FROM claims c WHERE c.revision_id = sr.revision_id) AS claim_count
                FROM sections s
                LEFT JOIN section_revisions sr ON sr.revision_id = s.current_revision_id
                LEFT JOIN artifacts a ON a.artifact_id = sr.ast_artifact_id
                ORDER BY s.display_order ASC, s.section_id ASC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def get_section_detail(self, section_id: str) -> dict[str, Any]:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT s.section_id, s.kind, s.current_revision_id, s.display_order, s.status,
                       sr.parent_revision_id, sr.ast_artifact_id, sr.content_hash, sr.author_kind, sr.created_at,
                       a.relative_path AS ast_relative_path
                FROM sections s
                LEFT JOIN section_revisions sr ON sr.revision_id = s.current_revision_id
                LEFT JOIN artifacts a ON a.artifact_id = sr.ast_artifact_id
                WHERE s.section_id = ?
                """,
                (section_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError(f"Section '{section_id}' not found", code="section_not_found")
        return dict(row)

    def list_section_revisions(self, section_id: str, limit: int = 20) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT sr.revision_id, sr.section_id, sr.parent_revision_id, sr.ast_artifact_id,
                       sr.content_hash, sr.author_kind, sr.created_at,
                       a.relative_path AS ast_relative_path
                FROM section_revisions sr
                JOIN artifacts a ON a.artifact_id = sr.ast_artifact_id
                WHERE sr.section_id = ?
                ORDER BY sr.created_at DESC
                LIMIT ?
                """,
                (section_id, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_revision_record(self, revision_id: str) -> dict[str, Any] | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT sr.revision_id, sr.section_id, sr.parent_revision_id, sr.ast_artifact_id,
                       sr.content_hash, sr.author_kind, sr.created_at,
                       a.relative_path AS ast_relative_path
                FROM section_revisions sr
                JOIN artifacts a ON a.artifact_id = sr.ast_artifact_id
                WHERE sr.revision_id = ?
                """,
                (revision_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def compute_current_manuscript_hash(self) -> str:
        sections = self.list_sections()
        canonical = [
            {
                "section_id": s["section_id"],
                "kind": s["kind"],
                "display_order": s["display_order"],
                "revision_id": s["current_revision_id"],
                "content_hash": s["content_hash"],
            }
            for s in sections
        ]
        return sha256_json(canonical)

    def ensure_manuscript_run(self) -> str:
        latest = self.get_latest_run()
        if latest is not None:
            return str(latest["run_id"])
        run_id = new_uuid()
        self.create_run(
            run_id=run_id,
            thread_id=f"manuscript:{self.project_id}",
            config_hash=sha256_json({"scope": "manuscript_manual", "project_id": self.project_id}),
            workflow_version="m5.0",
            policy_version_id=self.get_active_policy_version_id(),
            run_kind="initial",
        )
        return run_id

    def record_review_issues(
        self,
        *,
        run_id: str,
        issues: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        now_iso = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute("UPDATE review_issues SET status = 'stale' WHERE status = 'open'")
            for item in issues:
                issue_id = str(item.get("issue_id") or new_uuid())
                details = dict(item.get("details") or {})
                details.setdefault("perspective", item.get("perspective", "general"))
                details.setdefault("created_at", now_iso)
                conn.execute(
                    """
                    INSERT INTO review_issues(
                        issue_id, run_id, section_revision_id, claim_id, severity, category, status, details_json
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        issue_id,
                        run_id,
                        str(item["section_revision_id"]),
                        item.get("claim_id"),
                        str(item["severity"]),
                        str(item["category"]),
                        str(item.get("status") or "open"),
                        json.dumps(details, sort_keys=True),
                    ),
                )
        return self.list_review_issues(include_stale=False)

    def list_review_issues(self, *, include_stale: bool = False) -> list[dict[str, Any]]:
        where_clause = "" if include_stale else "WHERE status != 'stale'"
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT issue_id, run_id, section_revision_id, claim_id, severity, category, status, details_json
                FROM review_issues
                {where_clause}
                ORDER BY
                    CASE severity WHEN 'critical' THEN 0 WHEN 'major' THEN 1 WHEN 'minor' THEN 2 ELSE 3 END ASC,
                    issue_id ASC
                """
            ).fetchall()
        return [
            {
                "issue_id": str(r["issue_id"]),
                "run_id": str(r["run_id"]),
                "section_revision_id": str(r["section_revision_id"]),
                "claim_id": str(r["claim_id"]) if r["claim_id"] is not None else None,
                "severity": str(r["severity"]),
                "category": str(r["category"]),
                "status": str(r["status"]),
                "details": json.loads(str(r["details_json"])),
            }
            for r in rows
        ]

    def decide_review_issue(
        self,
        *,
        issue_id: str,
        status: str,
        resolution_note: str | None = None,
    ) -> dict[str, Any]:
        if status not in {"resolved", "wont_fix"}:
            raise ValidationError(f"Unsupported review issue decision '{status}'", code="invalid_issue_decision")
        with db_session(self.db_path, immediate=True) as conn:
            row = conn.execute("SELECT * FROM review_issues WHERE issue_id = ?", (issue_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Review issue '{issue_id}' not found", code="review_issue_not_found")
            details = json.loads(str(row["details_json"]))
            details["resolution_note"] = (resolution_note or "").strip()
            details["resolved_at"] = utc_now_iso()
            conn.execute(
                "UPDATE review_issues SET status = ?, details_json = ? WHERE issue_id = ?",
                (status, json.dumps(details, sort_keys=True), issue_id),
            )
        matches = [item for item in self.list_review_issues(include_stale=True) if item["issue_id"] == issue_id]
        return matches[0]

    def get_latest_approval_for_kind(
        self,
        *,
        kind: ApprovalKind,
        target_hash: str | None = None,
    ) -> ApprovalRecord | None:
        with db_session(self.db_path) as conn:
            if target_hash is not None:
                row = conn.execute(
                    """
                    SELECT * FROM approvals
                    WHERE kind = ? AND target_hash = ?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (kind.value, target_hash),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT * FROM approvals
                    WHERE kind = ?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (kind.value,),
                ).fetchone()
        return self._row_to_approval(row) if row is not None else None

    def list_artifacts_by_kinds(self, kinds: tuple[str, ...]) -> list[dict[str, Any]]:
        if not kinds:
            return []
        placeholders = ",".join("?" for _ in kinds)
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT artifact_id, kind, relative_path, sha256, bytes, producer_stage, created_at
                FROM artifacts
                WHERE kind IN ({placeholders})
                ORDER BY created_at DESC
                """,
                kinds,
            ).fetchall()
        return [dict(r) for r in rows]

    def create_or_get_pending_approval(
        self,
        *,
        run_id: str,
        kind: ApprovalKind,
        target_hash: str,
    ) -> ApprovalRecord:
        now = utc_now()
        now_iso = now.isoformat().replace("+00:00", "Z")
        with db_session(self.db_path, immediate=True) as conn:
            existing = conn.execute(
                """
                SELECT * FROM approvals
                WHERE run_id = ? AND kind = ? AND target_hash = ? AND status = 'pending'
                ORDER BY created_at DESC LIMIT 1
                """,
                (run_id, kind.value, target_hash),
            ).fetchone()
            if existing is not None:
                return self._row_to_approval(existing)

            # Mark any older pending approvals of same kind/run as stale
            conn.execute(
                """
                UPDATE approvals SET status = 'stale'
                WHERE run_id = ? AND kind = ? AND status = 'pending'
                """,
                (run_id, kind.value),
            )
            approval_id = new_uuid()
            conn.execute(
                """
                INSERT INTO approvals(
                    approval_id, run_id, kind, target_hash, status,
                    decision_json, created_at, decided_at
                )
                VALUES (?, ?, ?, ?, 'pending', NULL, ?, NULL)
                """,
                (approval_id, run_id, kind.value, target_hash, now_iso),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO events(run_id, type, stage_id, payload_json, created_at, dedupe_key)
                VALUES (?, 'approval.required', NULL, ?, ?, ?)
                """,
                (
                    run_id,
                    json.dumps({"approval_id": approval_id, "kind": kind.value, "target_hash": target_hash}, sort_keys=True),
                    now_iso,
                    f"approval:{approval_id}:required",
                ),
            )
            row = conn.execute("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)).fetchone()
            assert row is not None
            return self._row_to_approval(row)

    def get_approval(self, approval_id: str) -> ApprovalRecord:
        with db_session(self.db_path) as conn:
            row = conn.execute("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)).fetchone()
        if row is None:
            raise NotFoundError(f"Approval '{approval_id}' not found", code="approval_not_found")
        return self._row_to_approval(row)

    def list_approvals(self, run_id: str) -> list[ApprovalRecord]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM approvals WHERE run_id = ? ORDER BY created_at DESC",
                (run_id,),
            ).fetchall()
        return [self._row_to_approval(r) for r in rows]

    def decide_approval(
        self,
        *,
        run_id: str,
        approval_id: str,
        decision: str,
        expected_target_hash: str,
        note: str | None = None,
    ) -> ApprovalRecord:
        if decision not in {"approved", "rejected"}:
            raise ConflictError(f"Invalid approval decision '{decision}'")
        now_iso = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            row = conn.execute(
                "SELECT * FROM approvals WHERE approval_id = ? AND run_id = ?",
                (approval_id, run_id),
            ).fetchone()
            if row is None:
                raise NotFoundError(f"Approval '{approval_id}' not found", code="approval_not_found")
            if str(row["status"]) != "pending":
                raise ConflictError(
                    f"Approval '{approval_id}' is already in state '{row['status']}'",
                    code="approval_not_pending",
                )
            if str(row["target_hash"]) != expected_target_hash:
                raise StaleApprovalError(
                    "Approval target hash is stale; inspect latest artifact revision before approving.",
                    current_target_hash=str(row["target_hash"]),
                )
            decision_obj = {"decision": decision, "note": note or "", "expected_target_hash": expected_target_hash}
            conn.execute(
                """
                UPDATE approvals
                SET status = ?, decision_json = ?, decided_at = ?
                WHERE approval_id = ? AND status = 'pending' AND target_hash = ?
                """,
                (decision, json.dumps(decision_obj, sort_keys=True), now_iso, approval_id, expected_target_hash),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO events(run_id, type, stage_id, payload_json, created_at, dedupe_key)
                VALUES (?, 'approval.decided', NULL, ?, ?, ?)
                """,
                (
                    run_id,
                    json.dumps(
                        {"approval_id": approval_id, "decision": decision, "target_hash": expected_target_hash},
                        sort_keys=True,
                    ),
                    now_iso,
                    f"approval:{approval_id}:decided:{decision}",
                ),
            )
            updated = conn.execute("SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)).fetchone()
            assert updated is not None
            return self._row_to_approval(updated)

    def _row_to_approval(self, row: sqlite3.Row) -> ApprovalRecord:
        dec_raw = row["decision_json"]
        return ApprovalRecord(
            approval_id=str(row["approval_id"]),
            run_id=str(row["run_id"]),
            kind=ApprovalKind(str(row["kind"])),
            target_hash=str(row["target_hash"]),
            status=str(row["status"]),  # type: ignore[arg-type]
            decision=json.loads(str(dec_raw)) if dec_raw else None,
            created_at=datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00")),
            decided_at=(
                datetime.fromisoformat(str(row["decided_at"]).replace("Z", "+00:00"))
                if row["decided_at"] is not None
                else None
            ),
        )

    def summarize_provider_usage(self, *, since_minute_iso: str, since_day_iso: str) -> tuple[int, int, int]:
        with db_session(self.db_path) as conn:
            row_m = conn.execute(
                """
                SELECT COUNT(*) AS rpm, COALESCE(SUM(COALESCE(actual_tokens, reserved_tokens)), 0) AS tpm
                FROM provider_usage
                WHERE started_at >= ? AND status IN ('reserved', 'succeeded')
                """,
                (since_minute_iso,),
            ).fetchone()
            row_d = conn.execute(
                """
                SELECT COUNT(*) AS rpd
                FROM provider_usage
                WHERE started_at >= ? AND status IN ('reserved', 'succeeded')
                """,
                (since_day_iso,),
            ).fetchone()
        rpm = int(row_m["rpm"]) if row_m is not None else 0
        tpm = int(row_m["tpm"]) if row_m is not None else 0
        rpd = int(row_d["rpd"]) if row_d is not None else 0
        return rpm, tpm, rpd

    def reserve_provider_usage(
        self,
        *,
        call_id: str,
        provider: str,
        model: str,
        reserved_tokens: int,
        request_hash: str,
    ) -> None:
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO provider_usage(
                    call_id, provider, model, started_at, finished_at,
                    reserved_tokens, actual_tokens, status, request_hash
                )
                VALUES (?, ?, ?, ?, NULL, ?, NULL, 'reserved', ?)
                """,
                (call_id, provider, model, utc_now_iso(), reserved_tokens, request_hash),
            )

    def finalize_provider_usage(self, *, call_id: str, actual_tokens: int, status: str) -> None:
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                UPDATE provider_usage
                SET finished_at = ?, actual_tokens = ?, status = ?
                WHERE call_id = ?
                """,
                (utc_now_iso(), actual_tokens, status, call_id),
            )

    def get_provider_cache(self, *, cache_key: str) -> dict[str, Any] | None:
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT a.relative_path FROM provider_cache pc
                JOIN artifacts a ON a.artifact_id = pc.artifact_id
                WHERE pc.cache_key = ? AND a.valid = 1
                """,
                (cache_key,),
            ).fetchone()
        if row is None:
            return None
        path = safe_resolve_under(self.db_path.parent.parent, str(row["relative_path"]))
        if not path.is_file():
            return None
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else None

    def put_provider_cache(
        self,
        *,
        cache_key: str,
        provider: str,
        artifact_id: str,
        metadata: dict[str, Any],
    ) -> None:
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO provider_cache(
                    cache_key, provider, expires_at, artifact_id, metadata_json
                )
                VALUES (?, ?, NULL, ?, ?)
                """,
                (cache_key, provider, artifact_id, json.dumps(metadata, sort_keys=True)),
            )

    def record_discovery_query(
        self,
        *,
        query_text: str,
        provider_id: str,
        cursor_or_offset: str | None,
        result_count: int,
        status: str,
        error_detail: str | None = None,
    ) -> str:
        query_id = new_uuid()
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO discovery_queries(
                    query_id, query_text, provider_id, cursor_or_offset,
                    result_count, status, error_detail, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    query_id,
                    query_text,
                    provider_id,
                    cursor_or_offset,
                    result_count,
                    status,
                    error_detail,
                    utc_now_iso(),
                ),
            )
        return query_id

    @staticmethod
    def _retraction_rank(status_val: str) -> int:
        order = {
            "unknown": 0,
            "verified_clean": 1,
            "corrected": 2,
            "expression_of_concern": 3,
            "retracted": 4,
        }
        return order.get(status_val, 0)

    def _hydrate_paper_row(self, conn: sqlite3.Connection, row: sqlite3.Row) -> PaperRecordSummary:
        paper_id = str(row["paper_id"])
        meta = json.loads(str(row["metadata_json"]))
        authors = tuple(str(a) for a in json.loads(str(row["authors_json"])))

        ver_rows = conn.execute(
            "SELECT * FROM paper_versions WHERE paper_id = ? ORDER BY checked_at DESC",
            (paper_id,),
        ).fetchall()
        versions = tuple(
            PaperVersionSummary(
                version_id=str(v["version_id"]),
                paper_id=paper_id,
                provider_id=str(v["provider_id"]),
                version_type=str(v["version_type"]),
                metadata_hash=str(v["metadata_hash"]),
                source_url=str(v["source_url"]) if v["source_url"] is not None else None,
                retraction_status=str(v["retraction_status"]),
                checked_at=datetime.fromisoformat(str(v["checked_at"]).replace("Z", "+00:00")),
            )
            for v in ver_rows
        )

        loc_rows = conn.execute(
            "SELECT * FROM paper_locations WHERE paper_id = ? ORDER BY checked_at DESC",
            (paper_id,),
        ).fetchall()
        locations = tuple(
            PaperLocationSummary(
                location_id=str(loc["location_id"]),
                paper_id=paper_id,
                provider_id=str(loc["provider_id"]),
                resolved_url=str(loc["resolved_url"]),
                url_type=loc["url_type"],
                declared_license=str(loc["declared_license"]) if loc["declared_license"] is not None else None,
                version_label=str(loc["version_label"]) if loc["version_label"] is not None else None,
                access_status=str(loc["access_status"]),
                host=str(loc["host"]),
                checked_at=datetime.fromisoformat(str(loc["checked_at"]).replace("Z", "+00:00")),
            )
            for loc in loc_rows
        )

        src_rows = conn.execute(
            """
            SELECT s.*, a.relative_path, a.bytes, a.created_at
            FROM sources s
            JOIN artifacts a ON a.artifact_id = s.artifact_id
            WHERE s.paper_id = ?
            ORDER BY a.created_at DESC
            """,
            (paper_id,),
        ).fetchall()
        sources = tuple(
            SourceSummary(
                source_id=str(s["source_id"]),
                paper_id=paper_id,
                version_id=str(s["version_id"]) if s["version_id"] is not None else None,
                artifact_id=str(s["artifact_id"]),
                source_type=str(s["source_type"]),
                sha256=str(s["sha256"]),
                access_status=str(s["access_status"]),
                origin=str(s["origin"]),
                license=str(s["license"]) if s["license"] is not None else None,
                relative_path=str(s["relative_path"]),
                bytes=int(s["bytes"]),
                created_at=datetime.fromisoformat(str(s["created_at"]).replace("Z", "+00:00")),
            )
            for s in src_rows
        )

        updated_raw = row["updated_at"] if "updated_at" in row.keys() else None
        return PaperRecordSummary(
            paper_id=paper_id,
            normalized_doi=str(row["normalized_doi"]) if row["normalized_doi"] is not None else None,
            normalized_title=str(row["normalized_title"]),
            display_title=str(meta.get("display_title") or row["normalized_title"]),
            year=int(row["year"]) if row["year"] is not None else None,
            authors=authors,
            venue=str(row["venue"]) if row["venue"] is not None else None,
            publication_type=str(row["publication_type"]) if row["publication_type"] is not None else None,
            abstract=str(meta["abstract"]) if meta.get("abstract") else None,
            status=str(row["status"]),
            user_selected=bool(int(row["user_selected"])),
            retraction_status=str(row["retraction_status"]) if "retraction_status" in row.keys() else "unknown",
            screening_reason=str(row["screening_reason"]) if "screening_reason" in row.keys() and row["screening_reason"] is not None else None,
            retraction_override_reason=(
                str(row["retraction_override_reason"])
                if "retraction_override_reason" in row.keys() and row["retraction_override_reason"] is not None
                else None
            ),
            ambiguity_candidates=tuple(meta.get("ambiguity_candidates") or ()),
            versions=versions,
            locations=locations,
            sources=sources,
            updated_at=datetime.fromisoformat(str(updated_raw).replace("Z", "+00:00")) if updated_raw else None,
        )

    def upsert_paper_candidate(
        self,
        *,
        normalized_doi: str | None,
        normalized_title: str,
        display_title: str,
        year: int | None,
        authors: list[str],
        venue: str | None,
        publication_type: str | None,
        abstract: str | None,
        status: str,
        user_selected: bool,
        retraction_status: str = "unknown",
        provider_id: str,
        version_type: str = "publishedVersion",
        source_url: str | None = None,
        locations: list[dict[str, Any]] | None = None,
        extra_metadata: dict[str, Any] | None = None,
        screening_reason: str | None = None,
        selected_input: dict[str, Any] | None = None,
    ) -> PaperRecordSummary:
        now = utc_now_iso()
        clean_doi = normalized_doi.strip().lower() if normalized_doi and normalized_doi.strip() else None
        with db_session(self.db_path, immediate=True) as conn:
            existing: sqlite3.Row | None = None
            if clean_doi is not None:
                existing = conn.execute(
                    "SELECT * FROM papers WHERE normalized_doi = ?",
                    (clean_doi,),
                ).fetchone()
            if existing is None:
                if year is not None:
                    existing = conn.execute(
                        "SELECT * FROM papers WHERE normalized_title = ? AND (year = ? OR year IS NULL)",
                        (normalized_title, year),
                    ).fetchone()
                else:
                    existing = conn.execute(
                        "SELECT * FROM papers WHERE normalized_title = ?",
                        (normalized_title,),
                    ).fetchone()

            if existing is not None:
                paper_id = str(existing["paper_id"])
                merged_meta = json.loads(str(existing["metadata_json"]))
                if display_title and (not merged_meta.get("display_title") or len(display_title) > len(str(merged_meta.get("display_title")))):
                    merged_meta["display_title"] = display_title
                if abstract and not merged_meta.get("abstract"):
                    merged_meta["abstract"] = abstract
                if extra_metadata:
                    merged_meta.update(extra_metadata)

                old_authors = list(json.loads(str(existing["authors_json"])))
                final_authors = authors if len(authors) > len(old_authors) else old_authors
                final_year = existing["year"] if existing["year"] is not None else year
                final_venue = existing["venue"] if existing["venue"] else venue
                final_pub_type = existing["publication_type"] if existing["publication_type"] else publication_type
                final_doi = existing["normalized_doi"] or clean_doi
                final_selected = 1 if (int(existing["user_selected"]) == 1 or user_selected) else 0
                old_retraction = str(existing["retraction_status"])
                final_retraction = (
                    retraction_status
                    if self._retraction_rank(retraction_status) >= self._retraction_rank(old_retraction)
                    else old_retraction
                )
                old_status = str(existing["status"])
                final_status = old_status
                if old_status != "acquired":
                    if final_retraction == "retracted":
                        final_status = "retracted_excluded"
                    elif status in {"ambiguous", "unresolved_selected", "included", "excluded"}:
                        final_status = status

                selected_json = (
                    json.dumps(selected_input, sort_keys=True)
                    if selected_input is not None
                    else existing["selected_input_json"]
                )
                conn.execute(
                    """
                    UPDATE papers
                    SET normalized_doi = ?, year = ?, authors_json = ?, venue = ?,
                        publication_type = ?, metadata_json = ?, status = ?, user_selected = ?,
                        retraction_status = ?, screening_reason = COALESCE(?, screening_reason),
                        selected_input_json = ?, updated_at = ?
                    WHERE paper_id = ?
                    """,
                    (
                        final_doi,
                        final_year,
                        json.dumps(final_authors, ensure_ascii=False),
                        final_venue,
                        final_pub_type,
                        json.dumps(merged_meta, sort_keys=True, ensure_ascii=False),
                        final_status,
                        final_selected,
                        final_retraction,
                        screening_reason,
                        selected_json,
                        now,
                        paper_id,
                    ),
                )
            else:
                paper_id = new_uuid()
                meta_payload: dict[str, Any] = {
                    "display_title": display_title or normalized_title,
                    "abstract": abstract,
                }
                if extra_metadata:
                    meta_payload.update(extra_metadata)
                final_status = "retracted_excluded" if retraction_status == "retracted" else status
                conn.execute(
                    """
                    INSERT INTO papers(
                        paper_id, normalized_doi, normalized_title, year, authors_json,
                        venue, publication_type, metadata_json, status, user_selected,
                        retraction_status, screening_reason, retraction_override_reason,
                        selected_input_json, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                    """,
                    (
                        paper_id,
                        clean_doi,
                        normalized_title,
                        year,
                        json.dumps(authors, ensure_ascii=False),
                        venue,
                        publication_type,
                        json.dumps(meta_payload, sort_keys=True, ensure_ascii=False),
                        final_status,
                        1 if user_selected else 0,
                        retraction_status,
                        screening_reason,
                        json.dumps(selected_input, sort_keys=True) if selected_input is not None else None,
                        now,
                    ),
                )

            meta_hash = sha256_json(
                {
                    "doi": clean_doi,
                    "title": normalized_title,
                    "year": year,
                    "venue": venue,
                    "provider_id": provider_id,
                    "source_url": source_url,
                }
            )
            existing_ver = conn.execute(
                """
                SELECT version_id FROM paper_versions
                WHERE paper_id = ? AND provider_id = ? AND metadata_hash = ?
                """,
                (paper_id, provider_id, meta_hash),
            ).fetchone()
            if existing_ver is None:
                conn.execute(
                    """
                    INSERT INTO paper_versions(
                        version_id, paper_id, provider_id, version_type,
                        metadata_hash, source_url, retraction_status, checked_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        new_uuid(),
                        paper_id,
                        provider_id,
                        version_type,
                        meta_hash,
                        source_url,
                        retraction_status,
                        now,
                    ),
                )

            for loc in locations or ():
                conn.execute(
                    """
                    INSERT INTO paper_locations(
                        location_id, paper_id, provider_id, resolved_url, url_type,
                        declared_license, version_label, access_status, host, checked_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(paper_id, provider_id, resolved_url) DO UPDATE SET
                        declared_license = COALESCE(excluded.declared_license, paper_locations.declared_license),
                        version_label = COALESCE(excluded.version_label, paper_locations.version_label),
                        access_status = excluded.access_status,
                        checked_at = excluded.checked_at
                    """,
                    (
                        new_uuid(),
                        paper_id,
                        str(loc["provider_id"]),
                        str(loc["resolved_url"]),
                        str(loc["url_type"]),
                        loc.get("declared_license"),
                        loc.get("version_label"),
                        str(loc["access_status"]),
                        str(loc["host"]),
                        now,
                    ),
                )

            row = conn.execute("SELECT * FROM papers WHERE paper_id = ?", (paper_id,)).fetchone()
            assert row is not None
            return self._hydrate_paper_row(conn, row)

    def get_paper(self, paper_id: str) -> PaperRecordSummary:
        with db_session(self.db_path) as conn:
            row = conn.execute("SELECT * FROM papers WHERE paper_id = ?", (paper_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Paper '{paper_id}' not found", code="paper_not_found")
            return self._hydrate_paper_row(conn, row)

    def list_papers(
        self,
        *,
        status: str | None = None,
        user_selected: bool | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[PaperRecordSummary], int]:
        clauses: list[str] = []
        args: list[Any] = []
        if status:
            clauses.append("status = ?")
            args.append(status)
        if user_selected is not None:
            clauses.append("user_selected = ?")
            args.append(1 if user_selected else 0)
        if search and search.strip():
            like = f"%{search.strip().lower()}%"
            clauses.append("(normalized_title LIKE ? OR COALESCE(normalized_doi, '') LIKE ? OR LOWER(metadata_json) LIKE ?)")
            args.extend([like, like, like])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with db_session(self.db_path) as conn:
            total_row = conn.execute(f"SELECT COUNT(*) AS cnt FROM papers {where}", tuple(args)).fetchone()
            total = int(total_row["cnt"]) if total_row is not None else 0
            rows = conn.execute(
                f"""
                SELECT * FROM papers {where}
                ORDER BY user_selected DESC, COALESCE(year, 0) DESC, normalized_title ASC
                LIMIT ? OFFSET ?
                """,
                (*args, limit, offset),
            ).fetchall()
            return [self._hydrate_paper_row(conn, r) for r in rows], total

    def update_paper(
        self,
        paper_id: str,
        *,
        user_selected: bool | None = None,
        status: str | None = None,
        screening_reason: str | None = None,
        retraction_override_reason: str | None = None,
        resolved_candidate: dict[str, Any] | None = None,
    ) -> PaperRecordSummary:
        now = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            row = conn.execute("SELECT * FROM papers WHERE paper_id = ?", (paper_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Paper '{paper_id}' not found", code="paper_not_found")
            retraction_status = str(row["retraction_status"])
            existing_override = row["retraction_override_reason"]
            effective_override = retraction_override_reason.strip() if retraction_override_reason else existing_override

            meta = json.loads(str(row["metadata_json"]))
            new_doi = row["normalized_doi"]
            new_title = str(row["normalized_title"])
            new_year = row["year"]
            new_authors_json = str(row["authors_json"])
            new_venue = row["venue"]
            if resolved_candidate is not None:
                cand_doi = resolved_candidate.get("normalized_doi")
                if cand_doi:
                    new_doi = str(cand_doi).strip().lower()
                cand_retraction = str(resolved_candidate.get("retraction_status") or "unknown")
                if self._retraction_rank(cand_retraction) > self._retraction_rank(retraction_status):
                    retraction_status = cand_retraction
                cand_norm_title = str(resolved_candidate.get("normalized_title") or new_title)
                new_title = cand_norm_title
                meta["display_title"] = str(resolved_candidate.get("display_title") or cand_norm_title)
                meta["ambiguity_candidates"] = []
                if resolved_candidate.get("abstract"):
                    meta["abstract"] = str(resolved_candidate["abstract"])
                if resolved_candidate.get("year") is not None:
                    new_year = int(resolved_candidate["year"])
                if isinstance(resolved_candidate.get("authors"), list):
                    new_authors_json = json.dumps([str(a) for a in resolved_candidate["authors"]], ensure_ascii=False)
                if resolved_candidate.get("venue"):
                    new_venue = str(resolved_candidate["venue"])

            final_selected = int(row["user_selected"]) if user_selected is None else (1 if user_selected else 0)
            final_status = str(row["status"]) if status is None else status
            if resolved_candidate is not None and final_status in {"ambiguous", "unresolved_selected"}:
                final_status = "included"

            wants_active_or_pin = (
                (user_selected is True)
                or final_status not in {"excluded", "retracted_excluded"}
            )
            if retraction_status == "retracted" and wants_active_or_pin:
                if not effective_override or len(effective_override) < 8:
                    raise ValidationError(
                        "Cannot pin, include, or reactivate a retracted paper without an explicit scientific override reason (>= 8 chars).",
                        code="retracted_override_reason_required",
                    )
            if retraction_status == "retracted" and wants_active_or_pin and effective_override:
                final_status = "retracted_pinned" if str(row["status"]) != "acquired" else "acquired"

            if resolved_candidate is not None and new_doi is not None:
                dup = conn.execute(
                    "SELECT * FROM papers WHERE normalized_doi = ? AND paper_id != ?",
                    (new_doi, paper_id),
                ).fetchone()
                if dup is not None:
                    dup_id = str(dup["paper_id"])
                    if int(dup["user_selected"]) == 1:
                        final_selected = 1
                    if str(dup["status"]) == "acquired":
                        final_status = "acquired"
                    dup_retraction = str(dup["retraction_status"])
                    if self._retraction_rank(dup_retraction) > self._retraction_rank(retraction_status):
                        retraction_status = dup_retraction
                        if retraction_status == "retracted":
                            if not effective_override or len(effective_override) < 8:
                                raise ValidationError(
                                    "Cannot pin or include a retracted paper without an explicit scientific override reason (>= 8 chars).",
                                    code="retracted_override_reason_required",
                                )
                            final_status = "retracted_pinned" if final_status != "acquired" else "acquired"

                    conn.execute("UPDATE sources SET paper_id = ? WHERE paper_id = ?", (paper_id, dup_id))
                    conn.execute("UPDATE paper_versions SET paper_id = ? WHERE paper_id = ?", (paper_id, dup_id))
                    dup_locs = conn.execute("SELECT * FROM paper_locations WHERE paper_id = ?", (dup_id,)).fetchall()
                    for dloc in dup_locs:
                        conn.execute(
                            """
                            INSERT INTO paper_locations(
                                location_id, paper_id, provider_id, resolved_url, url_type,
                                declared_license, version_label, access_status, host, checked_at
                            )
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(paper_id, provider_id, resolved_url) DO NOTHING
                            """,
                            (
                                new_uuid(),
                                paper_id,
                                dloc["provider_id"],
                                dloc["resolved_url"],
                                dloc["url_type"],
                                dloc["declared_license"],
                                dloc["version_label"],
                                dloc["access_status"],
                                dloc["host"],
                                dloc["checked_at"],
                            ),
                        )
                    conn.execute("DELETE FROM papers WHERE paper_id = ?", (dup_id,))

            try:
                conn.execute(
                    """
                    UPDATE papers
                    SET normalized_doi = ?, normalized_title = ?, year = ?, authors_json = ?,
                        venue = ?, metadata_json = ?, status = ?, user_selected = ?,
                        retraction_status = ?,
                        screening_reason = COALESCE(?, screening_reason),
                        retraction_override_reason = ?,
                        updated_at = ?
                    WHERE paper_id = ?
                    """,
                    (
                        new_doi,
                        new_title,
                        new_year,
                        new_authors_json,
                        new_venue,
                        json.dumps(meta, sort_keys=True, ensure_ascii=False),
                        final_status,
                        final_selected,
                        retraction_status,
                        screening_reason,
                        effective_override,
                        now,
                        paper_id,
                    ),
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError(f"Another paper already owns DOI '{new_doi}'", code="duplicate_doi") from exc

            if resolved_candidate is not None:
                for loc in resolved_candidate.get("locations") or ():
                    conn.execute(
                        """
                        INSERT INTO paper_locations(
                            location_id, paper_id, provider_id, resolved_url, url_type,
                            declared_license, version_label, access_status, host, checked_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(paper_id, provider_id, resolved_url) DO UPDATE SET
                            declared_license = COALESCE(excluded.declared_license, paper_locations.declared_license),
                            access_status = excluded.access_status,
                            checked_at = excluded.checked_at
                        """,
                        (
                            new_uuid(),
                            paper_id,
                            str(loc["provider_id"]),
                            str(loc["resolved_url"]),
                            str(loc["url_type"]),
                            loc.get("declared_license"),
                            loc.get("version_label"),
                            str(loc["access_status"]),
                            str(loc["host"]),
                            now,
                        ),
                    )

            updated = conn.execute("SELECT * FROM papers WHERE paper_id = ?", (paper_id,)).fetchone()
            assert updated is not None
            return self._hydrate_paper_row(conn, updated)

    def mark_paper_acquired(self, paper_id: str) -> PaperRecordSummary:
        now = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            row = conn.execute("SELECT * FROM papers WHERE paper_id = ?", (paper_id,)).fetchone()
            if row is None:
                raise NotFoundError(f"Paper '{paper_id}' not found", code="paper_not_found")
            conn.execute(
                "UPDATE papers SET status = 'acquired', updated_at = ? WHERE paper_id = ?",
                (now, paper_id),
            )
            updated = conn.execute("SELECT * FROM papers WHERE paper_id = ?", (paper_id,)).fetchone()
            assert updated is not None
            return self._hydrate_paper_row(conn, updated)

    def add_paper_location(
        self,
        *,
        paper_id: str,
        provider_id: str,
        resolved_url: str,
        url_type: str,
        declared_license: str | None,
        version_label: str | None,
        access_status: str,
        host: str,
    ) -> None:
        now = utc_now_iso()
        with db_session(self.db_path, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO paper_locations(
                    location_id, paper_id, provider_id, resolved_url, url_type,
                    declared_license, version_label, access_status, host, checked_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(paper_id, provider_id, resolved_url) DO UPDATE SET
                    declared_license = COALESCE(excluded.declared_license, paper_locations.declared_license),
                    version_label = COALESCE(excluded.version_label, paper_locations.version_label),
                    access_status = excluded.access_status,
                    checked_at = excluded.checked_at
                """,
                (
                    new_uuid(),
                    paper_id,
                    provider_id,
                    resolved_url,
                    url_type,
                    declared_license,
                    version_label,
                    access_status,
                    host,
                    now,
                ),
            )

    def list_staged_claims(self, *, verification_state: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            if verification_state:
                rows = conn.execute(
                    "SELECT * FROM staged_claims WHERE verification_state = ? ORDER BY created_at DESC LIMIT ?",
                    (verification_state, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM staged_claims ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [
            {
                "claim_id": str(r["claim_id"]),
                "text": str(r["text"]),
                "claim_type": str(r["claim_type"]),
                "verification_state": str(r["verification_state"]),
                "evidence_ids": json.loads(str(r["evidence_ids_json"])),
                "result_ids": json.loads(str(r["result_ids_json"])),
                "contradicting_evidence_ids": json.loads(str(r["contradicting_evidence_ids_json"])),
                "uncertainty": r["uncertainty"],
                "rationale": r["rationale"],
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]

    def list_contributions(self, limit: int = 100) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM contributions ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "contribution_id": str(r["contribution_id"]),
                "statement": str(r["statement"]),
                "kind": str(r["kind"]),
                "evidence_ids": json.loads(str(r["evidence_ids_json"])),
                "result_ids": json.loads(str(r["result_ids_json"])),
                "limitations": json.loads(str(r["limitations_json"])),
                "confidence": str(r["confidence"]),
                "target_hash": str(r["target_hash"]),
                "approval_id": str(r["approval_id"]) if r["approval_id"] is not None else None,
                "status": str(r["status"]),
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]

    def decide_contribution(
        self,
        *,
        contribution_id: str,
        decision: str,
        expected_target_hash: str,
        note: str | None = None,
    ) -> dict[str, Any]:
        with db_session(self.db_path, immediate=True) as conn:
            row = conn.execute(
                "SELECT * FROM contributions WHERE contribution_id = ?",
                (contribution_id,),
            ).fetchone()
            if row is None:
                raise NotFoundError(f"Contribution '{contribution_id}' not found", code="contribution_not_found")
            if str(row["target_hash"]) != expected_target_hash:
                raise StaleApprovalError(
                    "Contribution target_hash does not match latest content.",
                    current_target_hash=str(row["target_hash"]),
                )
            new_status = "approved" if decision == "approved" else "rejected"
            conn.execute(
                "UPDATE contributions SET status = ? WHERE contribution_id = ?",
                (new_status, contribution_id),
            )
            if row["approval_id"] is not None:
                conn.execute(
                    "UPDATE approvals SET status = ?, decision_json = ?, decided_at = ? WHERE approval_id = ? AND target_hash = ?",
                    (new_status, json.dumps({"decision": new_status, "note": note}), utc_now_iso(), str(row["approval_id"]), expected_target_hash),
                )
        items = [c for c in self.list_contributions(limit=200) if c["contribution_id"] == contribution_id]
        return items[0]
