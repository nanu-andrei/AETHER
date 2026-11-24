"""Application service for project creation, listing, and isolated workspace bootstrap."""

from __future__ import annotations

import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from aether import __version__
from aether.config.project_config import (
    ProjectConfig,
    ProjectIdentityConfig,
    ResearchScopeConfig,
    SelectedPaperInput,
)
from aether.config.settings import Settings
from aether.domain.errors import ConflictError
from aether.domain.ids import new_uuid, sha256_bytes, utc_now, utc_now_iso, validate_slug
from aether.domain.schemas import ArtifactRecord, ProjectSummary, RunSummary
from aether.domain.statuses import FreshnessStatus, RunStatus
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session, init_wal
from aether.storage.paths import ensure_project_tree, safe_resolve_under
from aether.storage.repositories import CatalogRepository, ProjectRepository


def _atomic_write_text(target: Path, text: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
    finally:
        Path(tmp).unlink(missing_ok=True)


class ProjectService:
    """Shared project lifecycle service used identically by CLI, API, and Worker."""

    def __init__(self, settings: Settings, *, repo_root: Path | None = None) -> None:
        self.settings = settings
        self.repo_root = (repo_root or Path.cwd()).resolve()
        self.data_root = settings.resolved_data_root(self.repo_root)
        self.catalog = CatalogRepository(self.data_root / "catalog.sqlite")

    def ensure_catalog(self) -> str:
        self.data_root.mkdir(parents=True, exist_ok=True)
        self.catalog.ensure_ready()
        instance_id = self.catalog.get_or_create_instance_id()
        self.catalog.set_metadata("release_version", __version__)
        return instance_id

    def create_project(
        self,
        *,
        slug: str,
        display_name: str,
        objective: str,
        language: str = "en",
        selected_papers: list[dict[str, Any]] | None = None,
    ) -> ProjectSummary:
        self.ensure_catalog()
        validate_slug(slug)
        project_root = safe_resolve_under(self.data_root, slug)
        if (project_root / "database" / "research.sqlite").exists():
            raise ConflictError(f"Project directory for '{slug}' already exists")

        parsed_papers = [SelectedPaperInput.model_validate(item) for item in (selected_papers or [])]
        cfg = ProjectConfig(
            project=ProjectIdentityConfig(id=slug, language=language),
            research=ResearchScopeConfig(objective=objective, selected_papers=parsed_papers),
        )

        project_id = new_uuid()
        tree = ensure_project_tree(project_root)
        yaml_text = yaml.safe_dump(cfg.model_dump(mode="json"), sort_keys=False, allow_unicode=True)
        _atomic_write_text(project_root / "project.yaml", yaml_text)

        research_db = tree["database"] / "research.sqlite"
        checkpoints_db = tree["database"] / "checkpoints.sqlite"
        proj_repo = ProjectRepository(research_db, project_id=project_id)
        proj_repo.ensure_ready()
        init_wal(checkpoints_db)

        # Seed immutable baseline policy_versions row so every run has a valid initial policy.
        policy_bytes = b'{"policy_version":"v1-baseline","guardrails_locked":true}\n'
        policy_sha, _ = put_blob_bytes(tree["sources/blobs"], policy_bytes)
        policy_rel = f"sources/blobs/{policy_sha[:2]}/{policy_sha}"
        art_id = new_uuid()
        now = utc_now()
        proj_repo.register_artifact(
            ArtifactRecord(
                artifact_id=art_id,
                kind="policy_config",
                relative_path=policy_rel,
                sha256=policy_sha,
                bytes=len(policy_bytes),
                schema_version=1,
                producer_stage="STG-01",
                created_at=now,
            )
        )
        skill_manifest_hash = sha256_bytes(b"baseline-v1")
        with db_session(research_db, immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO policy_versions(
                    policy_version_id, parent_id, config_artifact_id,
                    skill_manifest_hash, policy_hash, approval_id, state, created_at
                )
                VALUES (?, NULL, ?, ?, ?, NULL, 'active', ?)
                """,
                ("pol-v1-baseline", art_id, skill_manifest_hash, policy_sha, utc_now_iso()),
            )

        record = self.catalog.create_project(
            project_id=project_id,
            slug=slug,
            root=str(project_root),
            display_name=display_name.strip() or slug,
        )
        return ProjectSummary(
            project_id=project_id,
            slug=slug,
            display_name=record["display_name"],
            objective=objective,
            language=language,
            stage_status_summary=None,
            latest_run=None,
            created_at=datetime.fromisoformat(record["created_at"].replace("Z", "+00:00")),
            archived_at=None,
        )

    def list_projects(self, *, limit: int = 50, offset: int = 0) -> list[ProjectSummary]:
        self.ensure_catalog()
        rows = self.catalog.list_projects(limit=limit, offset=offset)
        return [self._hydrate_project_summary(row) for row in rows]

    def get_project(self, project_id_or_slug: str) -> ProjectSummary:
        self.ensure_catalog()
        row = self.catalog.get_project(project_id_or_slug)
        return self._hydrate_project_summary(row)

    def _hydrate_project_summary(self, row: dict[str, Any]) -> ProjectSummary:
        project_root = Path(row["root"])
        objective = ""
        language = "en"
        cfg_path = project_root / "project.yaml"
        if cfg_path.is_file():
            try:
                raw_cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
                objective = str(raw_cfg.get("research", {}).get("objective", ""))
                language = str(raw_cfg.get("project", {}).get("language", "en"))
            except Exception:
                objective = ""

        latest_run: RunSummary | None = None
        research_db = project_root / "database" / "research.sqlite"
        if research_db.is_file():
            repo = ProjectRepository(research_db, project_id=row["project_id"])
            run_row = repo.get_latest_run()
            if run_row is not None:
                latest_run = RunSummary(
                    run_id=str(run_row["run_id"]),
                    thread_id=str(run_row["thread_id"]),
                    project_id=str(run_row["project_id"]),
                    run_kind=run_row["run_kind"],
                    status=RunStatus(run_row["status"]),
                    freshness=FreshnessStatus(run_row["freshness"]),
                    active_stage=run_row["active_stage"],
                    config_hash=str(run_row["config_hash"]),
                    workflow_version=str(run_row["workflow_version"]),
                    created_at=datetime.fromisoformat(str(run_row["created_at"]).replace("Z", "+00:00")),
                    updated_at=datetime.fromisoformat(str(run_row["updated_at"]).replace("Z", "+00:00")),
                    error_code=run_row["error_code"],
                    last_event_seq=int(run_row["last_event_seq"]),
                )

        return ProjectSummary(
            project_id=str(row["project_id"]),
            slug=str(row["slug"]),
            display_name=str(row["display_name"]),
            objective=objective,
            language=language,
            stage_status_summary=None,
            latest_run=latest_run,
            created_at=datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00")),
            archived_at=(
                datetime.fromisoformat(str(row["archived_at"]).replace("Z", "+00:00"))
                if row["archived_at"]
                else None
            ),
        )
