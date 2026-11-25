"""Application service for AETHER Scriptorium: ranked venues, exemplar profiling, style RAG, originality, and rubric."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from aether.config.settings import Settings
from aether.domain.schemas import ApprovalRecord, StyleOverviewResponse
from aether.storage.db import db_session
from aether.storage.repositories import CatalogRepository, ProjectRepository
from aether.writing_style.originality import run_originality_check
from aether.writing_style.profiles import (
    build_style_patterns_and_profile,
    decide_style_profile_approval,
    list_style_profiles,
)
from aether.writing_style.ranking import load_ranking_snapshot, verify_venue_rank
from aether.writing_style.retrieval import search_style_patterns
from aether.writing_style.review import run_style_review
from aether.writing_style.selection import (
    invalidate_paper_exemplars_and_profiles,
    list_exemplars,
    register_and_verify_exemplar,
)


class StyleAppService:
    """Orchestrates ICORE venue verification, isolated Style RAG, originality checks, and rubric reviews."""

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

    def get_overview(self, project_id_or_slug: str) -> StyleOverviewResponse:
        project_id, _root, repo = self._resolve_project(project_id_or_slug)
        snap = load_ranking_snapshot(self.repo_root, snapshot_id="ICORE2026")
        with db_session(repo.db_path) as conn:
            orig_row = conn.execute(
                "SELECT * FROM originality_checks ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
            rev_row = conn.execute(
                "SELECT * FROM style_reviews ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
            pat_rows = [
                {
                    "pattern_id": str(r["pattern_id"]),
                    "version": int(r["version"]),
                    "article_type": str(r["article_type"]),
                    "section_role": str(r["section_role"]),
                    "ordered_moves": json.loads(str(r["ordered_moves_json"])),
                    "recommendation": str(r["recommendation"]),
                    "status": str(r["status"]),
                }
                for r in conn.execute("SELECT * FROM style_patterns ORDER BY created_at DESC LIMIT 20").fetchall()
            ]
        return StyleOverviewResponse(
            project_id=project_id,
            ranking_snapshot_id=snap.snapshot_id,
            ranking_snapshot_sha256=snap.snapshot_sha256,
            venues=[v.model_dump(mode="json") for v in snap.venues],
            exemplars=list_exemplars(repo),
            profiles=list_style_profiles(repo),
            active_patterns=pat_rows,
            latest_originality=dict(orig_row) if orig_row else None,
            latest_style_review=dict(rev_row) if rev_row else None,
        )

    def verify_venue(
        self,
        *,
        venue_name: str,
        canonical_venue_id: str | None = None,
        track_label: str = "main_track",
        publication_type: str = "full_research",
        snapshot_id: str = "ICORE2026",
    ) -> dict[str, Any]:
        snap = load_ranking_snapshot(self.repo_root, snapshot_id=snapshot_id)
        entry, rank, track_ok, detail = verify_venue_rank(
            snap,
            venue_name=venue_name,
            canonical_venue_id=canonical_venue_id,
            track_label=track_label,
            publication_type=publication_type,
        )
        return {
            "snapshot_id": snap.snapshot_id,
            "snapshot_sha256": snap.snapshot_sha256,
            "venue": entry.model_dump(mode="json") if entry else None,
            "rank": rank.value,
            "full_research_track_verified": track_ok,
            "eligible_tier": rank.value in {"A*", "A", "B"} and track_ok,
            "detail": detail,
        }

    def verify_exemplar(
        self,
        project_id_or_slug: str,
        *,
        paper_id: str,
        venue_name: str,
        canonical_venue_id: str | None = None,
        publication_year: int | None = None,
        track_label: str = "main_track",
        publication_type: str = "full_research",
        publication_verified: bool = True,
        rights_reviewed: bool = True,
        local_processing_allowed: bool = True,
        external_processing_allowed: bool = False,
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return register_and_verify_exemplar(
            repo_root=self.repo_root,
            project_root=project_root,
            repo=repo,
            paper_id=paper_id,
            venue_name=venue_name,
            canonical_venue_id=canonical_venue_id,
            publication_year=publication_year,
            track_label=track_label,
            publication_type=publication_type,
            publication_verified=publication_verified,
            rights_reviewed=rights_reviewed,
            local_processing_allowed=local_processing_allowed,
            external_processing_allowed=external_processing_allowed,
        )

    def invalidate_exemplar(
        self,
        project_id_or_slug: str,
        *,
        paper_id: str,
        reason: str,
    ) -> dict[str, int]:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        return invalidate_paper_exemplars_and_profiles(repo, paper_id=paper_id, reason=reason)

    def build_profile(
        self,
        project_id_or_slug: str,
        *,
        article_type: str = "systems_research",
        allow_limited: bool = True,
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return build_style_patterns_and_profile(
            project_root=project_root,
            repo=repo,
            article_type=article_type,
            allow_limited=allow_limited,
        )

    def decide_profile(
        self,
        project_id_or_slug: str,
        *,
        profile_version_id: str,
        decision: Literal["approved", "rejected"],
        expected_profile_hash: str,
        note: str | None = None,
    ) -> ApprovalRecord:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        return decide_style_profile_approval(
            repo=repo,
            profile_version_id=profile_version_id,
            decision=decision,
            expected_profile_hash=expected_profile_hash,
            note=note,
        )

    def search_patterns(
        self,
        project_id_or_slug: str,
        *,
        section_role: str | None = None,
        article_type: str | None = None,
        query: str | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        return search_style_patterns(
            repo,
            section_role=section_role,
            article_type=article_type,
            query=query,
            limit=limit,
        )

    def run_originality(self, project_id_or_slug: str) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return run_originality_check(project_root=project_root, repo=repo)

    def run_style_review(
        self,
        project_id_or_slug: str,
        *,
        profile_version_id: str | None = None,
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return run_style_review(project_root=project_root, repo=repo, profile_version_id=profile_version_id)
