"""Application service for Mnemosyne graph memory, revision planning, feedback, policies, and Obsidian vault."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from aether.config.settings import Settings
from aether.domain.schemas import (
    ApprovalRecord,
    GraphNeighborhoodResponse,
    GraphStatusResponse,
    MemoryOverviewResponse,
    ObsidianExportResponse,
)
from aether.manuscript.schema import SectionBlock, SectionDocument
from aether.memory.evolution import (
    activate_policy_version,
    evaluate_policy_candidate,
    list_learning_state,
    propose_lesson_version,
    propose_policy_candidate,
    record_feedback,
    rollback_policy_version,
)
from aether.memory.graph_store import open_project_graph_store
from aether.memory.models import MemoryContext, PolicyConfigSpec
from aether.memory.projection import reconcile_outbox
from aether.memory.recall import _ensure_baseline_policy_id, recall_memory_context
from aether.memory.revisions import (
    apply_candidate_revision,
    compare_snapshots,
    create_manuscript_snapshot,
    decide_revision_candidate,
    list_snapshots_and_branches,
    submit_revision_request,
)
from aether.memory.vault import export_obsidian_vault
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import CatalogRepository, ProjectRepository


class MemoryAppService:
    """Project-isolated Mnemosyne orchestration service across API, CLI, and workflow layers."""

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

    def get_status(self, project_id_or_slug: str, *, force_rebuild: bool = False) -> GraphStatusResponse:
        project_id, project_root, repo = self._resolve_project(project_id_or_slug)
        _ensure_baseline_policy_id(project_root, repo)
        res = reconcile_outbox(project_root=project_root, repo=repo, force_rebuild=force_rebuild)
        return GraphStatusResponse(
            project_id=project_id,
            generation_id=str(res["generation_id"]),
            backend_kind=res["backend_kind"],
            ladybug_native_loaded=bool(res["ladybug_native_loaded"]),
            highwater_seq=int(res["highwater_seq"]),
            node_count=int(res["node_count"]),
            edge_count=int(res["edge_count"]),
            rebuilt=bool(res.get("rebuilt", False)),
            replayed_events=int(res.get("replayed_events", 0)),
        )

    def get_overview(self, project_id_or_slug: str) -> MemoryOverviewResponse:
        project_id, _root, repo = self._resolve_project(project_id_or_slug)
        status_rec = self.get_status(project_id_or_slug)
        rev_data = list_snapshots_and_branches(repo)
        learn_data = list_learning_state(repo)
        return MemoryOverviewResponse(
            project_id=project_id,
            status=status_rec,
            snapshots=rev_data["snapshots"],
            branches=rev_data["branches"],
            revision_plans=rev_data["revision_plans"],
            policies=learn_data["policies"],
            lessons=learn_data["lessons"],
            evaluations=learn_data["evaluations"],
            feedback=learn_data["feedback"],
        )

    def get_neighborhood(
        self,
        project_id_or_slug: str,
        *,
        root_ids: list[str] | None = None,
        max_hops: int = 3,
    ) -> GraphNeighborhoodResponse:
        project_id, project_root, repo = self._resolve_project(project_id_or_slug)
        res = reconcile_outbox(project_root=project_root, repo=repo)
        gen_id = str(res["generation_id"])
        gen_dir = safe_resolve_under(project_root, f"memory/graph/{gen_id}")
        store = open_project_graph_store(gen_dir, project_id=repo.project_id)
        try:
            data = store.query_neighborhood(root_ids or [], max_hops=max_hops, max_nodes=200, max_edges=500)
        finally:
            store.close()
        return GraphNeighborhoodResponse(
            project_id=project_id,
            generation_id=gen_id,
            backend_kind=data["backend_kind"],
            nodes=data["nodes"],
            edges=data["edges"],
            truncated=bool(data["truncated"]),
            latency_ms=float(data["latency_ms"]),
        )

    def recall(
        self,
        project_id_or_slug: str,
        *,
        target_section_id: str | None = None,
        query: str | None = None,
    ) -> MemoryContext:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return recall_memory_context(
            project_root=project_root,
            repo=repo,
            target_section_id=target_section_id,
            query=query,
        )

    def create_snapshot(self, project_id_or_slug: str, *, branch_name: str = "main") -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return create_manuscript_snapshot(project_root=project_root, repo=repo, branch_name=branch_name)

    def compare_snapshots(
        self,
        project_id_or_slug: str,
        *,
        old_snapshot_id: str,
        new_snapshot_id: str,
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return compare_snapshots(
            project_root=project_root,
            repo=repo,
            old_snapshot_id=old_snapshot_id,
            new_snapshot_id=new_snapshot_id,
        )

    def submit_revision_request(
        self,
        project_id_or_slug: str,
        *,
        base_snapshot_id: str,
        request_text: str,
        target_section_ids: list[str],
        expected_main_head_id: str | None = None,
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return submit_revision_request(
            project_root=project_root,
            repo=repo,
            base_snapshot_id=base_snapshot_id,
            request_text=request_text,
            target_section_ids=target_section_ids,
            expected_main_head_id=expected_main_head_id,
        )

    def apply_candidate(
        self,
        project_id_or_slug: str,
        *,
        request_id: str,
        section_id: str,
        section_kind: str,
        title: str,
        blocks: list[SectionBlock],
        is_synthetic: bool = False,
        expected_section_revision_id: str | None = None,
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        doc = SectionDocument(
            section_id=section_id,
            section_kind=section_kind,
            title=title,
            is_synthetic=is_synthetic,
            blocks=blocks,
        )
        return apply_candidate_revision(
            project_root=project_root,
            repo=repo,
            request_id=request_id,
            revised_section=doc,
            expected_section_revision_id=expected_section_revision_id,
        )

    def decide_candidate(
        self,
        project_id_or_slug: str,
        *,
        candidate_snapshot_id: str,
        decision: Literal["approved", "rejected"],
        expected_snapshot_hash: str,
        expected_main_head_id: str | None = None,
        note: str | None = None,
    ) -> ApprovalRecord:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return decide_revision_candidate(
            project_root=project_root,
            repo=repo,
            candidate_snapshot_id=candidate_snapshot_id,
            decision=decision,
            expected_snapshot_hash=expected_snapshot_hash,
            expected_main_head_id=expected_main_head_id,
            note=note,
        )

    def add_feedback(
        self,
        project_id_or_slug: str,
        *,
        target_kind: Literal["ManuscriptSnapshot", "SectionRevision", "ReviewIssue", "Decision"],
        target_id: str,
        category: str,
        decision: str,
        notes: str,
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return record_feedback(
            project_root=project_root,
            repo=repo,
            target_kind=target_kind,
            target_id=target_id,
            author_kind="human",
            category=category,
            decision=decision,
            notes=notes,
        )

    def propose_lesson(
        self,
        project_id_or_slug: str,
        *,
        task_family: str,
        category: str,
        lesson_text: str,
        applicability: dict[str, Any] | None = None,
        risk: Literal["low", "medium", "high"] = "low",
        scope: Literal["project", "shared_sanitized"] = "project",
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return propose_lesson_version(
            project_root=project_root,
            repo=repo,
            task_family=task_family,
            category=category,
            lesson_text=lesson_text,
            applicability=applicability or {"section_kind": "any"},
            risk=risk,
            scope=scope,
        )

    def propose_policy(
        self,
        project_id_or_slug: str,
        *,
        config: PolicyConfigSpec,
        parent_policy_id: str | None = None,
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return propose_policy_candidate(
            project_root=project_root,
            repo=repo,
            config=config,
            parent_policy_id=parent_policy_id,
        )

    def evaluate_policy(
        self,
        project_id_or_slug: str,
        *,
        candidate_policy_id: str,
        baseline_policy_id: str | None = None,
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return evaluate_policy_candidate(
            project_root=project_root,
            repo=repo,
            candidate_policy_id=candidate_policy_id,
            baseline_policy_id=baseline_policy_id,
        )

    def activate_policy(
        self,
        project_id_or_slug: str,
        *,
        candidate_policy_id: str,
        expected_policy_hash: str,
        note: str | None = None,
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return activate_policy_version(
            project_root=project_root,
            repo=repo,
            candidate_policy_id=candidate_policy_id,
            expected_policy_hash=expected_policy_hash,
            note=note,
        )

    def rollback_policy(
        self,
        project_id_or_slug: str,
        *,
        target_policy_id: str,
        reason: str = "Human-triggered safe policy rollback",
    ) -> dict[str, Any]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        return rollback_policy_version(
            project_root=project_root,
            repo=repo,
            target_policy_id=target_policy_id,
            reason=reason,
        )

    def export_vault(self, project_id_or_slug: str) -> ObsidianExportResponse:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        res = export_obsidian_vault(project_root=project_root, repo=repo)
        return ObsidianExportResponse(**res)
