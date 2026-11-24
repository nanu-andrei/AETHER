"""Canonical SQLite repositories for catalog.sqlite and per-project research.sqlite."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from aether.domain.errors import ConflictError, NotFoundError
from aether.domain.ids import new_uuid, sha256_bytes, utc_now, utc_now_iso, validate_slug
from aether.domain.schemas import ArtifactRecord, DomainEvent
from aether.storage.db import apply_migrations, db_session
from aether.storage.migrations import CATALOG_MIGRATIONS, RESEARCH_MIGRATIONS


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
