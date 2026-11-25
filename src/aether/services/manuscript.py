"""Application service for structured manuscript authoring, figures, 6-perspective review, and export."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Literal

from aether.config.settings import Settings
from aether.domain.errors import NotFoundError, ValidationError
from aether.domain.schemas import (
    ApprovalRecord,
    ArtifactRecord,
    EvidenceSummary,
    ExperimentResultSummary,
    ExportBundleResponse,
    FigureGenerateResponse,
    ManuscriptOverviewResponse,
    ManuscriptSectionDetailResponse,
    ReviewIssueSummary,
    ReviewOverviewResponse,
    SectionRevisionItem,
    SectionSummary,
)
from aether.domain.statuses import ApprovalKind
from aether.manuscript.authoring import load_section_detail, save_section_document
from aether.manuscript.export import export_manuscript_bundle
from aether.manuscript.figures import generate_metrics_figure
from aether.manuscript.review import REVIEW_PERSPECTIVES, run_six_perspective_review
from aether.manuscript.schema import SectionBlock, SectionDocument
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import CatalogRepository, ProjectRepository


class ManuscriptAppService:
    """Orchestrates AST authoring, figure building, review tribunal, approval gate, and export."""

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

    def get_overview(self, project_id_or_slug: str) -> ManuscriptOverviewResponse:
        project_id, _root, repo = self._resolve_project(project_id_or_slug)
        sections = tuple(
            SectionSummary(
                section_id=str(s["section_id"]),
                kind=str(s["kind"]),
                current_revision_id=str(s["current_revision_id"]) if s["current_revision_id"] else None,
                display_order=int(s["display_order"]),
                status=str(s["status"]),
                claim_count=int(s["claim_count"]),
            )
            for s in repo.list_sections()
        )
        fig_rows = repo.list_artifacts_by_kinds(("figure_png", "figure_svg"))
        figures = tuple(
            ArtifactRecord(
                artifact_id=str(r["artifact_id"]),
                kind=str(r["kind"]),
                relative_path=str(r["relative_path"]),
                sha256=str(r["sha256"]),
                bytes=int(r["bytes"]),
                schema_version=1,
                producer_stage=str(r["producer_stage"]),
                created_at=datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00")),
            )
            for r in fig_rows
        )
        ev_rows = [r for r in repo.list_evidence(limit=200) if r["status"] == "span_verified"]
        evidence = tuple(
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
            for r in ev_rows
        )
        res_rows = repo.list_experiment_results(limit=200)
        results = tuple(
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
            for r in res_rows
        )
        return ManuscriptOverviewResponse(
            project_id=project_id,
            manuscript_hash=repo.compute_current_manuscript_hash(),
            sections=sections,
            figures=figures,
            verified_evidence=evidence,
            experiment_results=results,
        )

    def get_section_detail(self, project_id_or_slug: str, section_id: str) -> ManuscriptSectionDetailResponse:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        detail = load_section_detail(project_root=project_root, repo=repo, section_id=section_id)
        return ManuscriptSectionDetailResponse(
            section_id=detail["section_id"],
            section_kind=detail["section_kind"],
            display_order=detail["display_order"],
            status=detail["status"],
            revision_id=detail["revision_id"],
            parent_revision_id=detail["parent_revision_id"],
            content_hash=detail["content_hash"],
            rendered_markdown=detail["rendered_markdown"],
            diff_unified=detail["diff_unified"],
            diff_added_lines=detail["diff_added_lines"],
            diff_removed_lines=detail["diff_removed_lines"],
            document=detail["document"].model_dump(mode="json"),
            revisions=tuple(
                SectionRevisionItem(
                    revision_id=str(r["revision_id"]),
                    section_id=str(r["section_id"]),
                    parent_revision_id=str(r["parent_revision_id"]) if r["parent_revision_id"] else None,
                    ast_artifact_id=str(r["ast_artifact_id"]),
                    content_hash=str(r["content_hash"]),
                    author_kind=str(r["author_kind"]),
                    created_at=str(r["created_at"]),
                )
                for r in detail["revisions"]
            ),
        )

    def save_section(
        self,
        project_id_or_slug: str,
        *,
        section_id: str,
        section_kind: str,
        title: str,
        blocks: list[SectionBlock],
        is_synthetic: bool = False,
        author_kind: str = "human",
        expected_revision_id: str | None = None,
        check_concurrency: bool = True,
    ) -> ManuscriptSectionDetailResponse:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        doc = SectionDocument(
            section_id=section_id,
            section_kind=section_kind,
            title=title,
            is_synthetic=is_synthetic,
            blocks=blocks,
        )
        save_section_document(
            project_root=project_root,
            repo=repo,
            doc=doc,
            author_kind=author_kind,
            expected_revision_id=expected_revision_id,
            check_concurrency=check_concurrency,
        )
        return self.get_section_detail(project_id_or_slug, section_id)

    def generate_figure(
        self,
        project_id_or_slug: str,
        *,
        result_ids: list[str] | None = None,
        title: str = "Deterministic Experiment Metrics",
    ) -> FigureGenerateResponse:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        res = generate_metrics_figure(
            project_root=project_root,
            repo=repo,
            result_ids=result_ids,
            title=title,
        )
        return FigureGenerateResponse(**res.model_dump())

    def get_artifact_bytes(
        self,
        project_id_or_slug: str,
        *,
        artifact_id: str,
        expected_kinds: tuple[str, ...],
    ) -> tuple[bytes, str]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        art = repo.get_artifact(artifact_id)
        if art is None or art["kind"] not in expected_kinds:
            raise NotFoundError(f"Artifact '{artifact_id}' not found", code="artifact_not_found")
        abs_path = safe_resolve_under(project_root, str(art["relative_path"]))
        if not abs_path.is_file():
            raise NotFoundError(f"Artifact blob missing on disk for '{artifact_id}'", code="artifact_blob_missing")
        return abs_path.read_bytes(), str(art["kind"])

    def get_review_overview(self, project_id_or_slug: str) -> ReviewOverviewResponse:
        project_id, _root, repo = self._resolve_project(project_id_or_slug)
        manuscript_hash = repo.compute_current_manuscript_hash()
        issues = repo.list_review_issues(include_stale=False)
        blocking = [i for i in issues if i["status"] == "open" and i["severity"] in {"critical", "major"}]
        approval = repo.get_latest_approval_for_kind(kind=ApprovalKind.FINAL_MANUSCRIPT)
        return ReviewOverviewResponse(
            project_id=project_id,
            manuscript_hash=manuscript_hash,
            perspectives_evaluated=REVIEW_PERSPECTIVES,
            issues=tuple(ReviewIssueSummary(**i) for i in issues),
            open_blocking_count=len(blocking),
            ready_for_final_approval=len(blocking) == 0 and bool(repo.list_sections()),
            final_approval=approval,
        )

    def run_review(self, project_id_or_slug: str) -> ReviewOverviewResponse:
        project_id, project_root, repo = self._resolve_project(project_id_or_slug)
        out = run_six_perspective_review(project_root=project_root, repo=repo)
        approval = repo.get_latest_approval_for_kind(kind=ApprovalKind.FINAL_MANUSCRIPT)
        if out["ready_for_final_approval"]:
            approval = repo.create_or_get_pending_approval(
                run_id=out["run_id"],
                kind=ApprovalKind.FINAL_MANUSCRIPT,
                target_hash=out["manuscript_hash"],
            )
        return ReviewOverviewResponse(
            project_id=project_id,
            manuscript_hash=out["manuscript_hash"],
            perspectives_evaluated=tuple(out["perspectives_evaluated"]),
            issues=tuple(ReviewIssueSummary(**i) for i in out["issues"]),
            open_blocking_count=out["open_blocking_count"],
            ready_for_final_approval=out["ready_for_final_approval"],
            final_approval=approval,
        )

    def decide_issue(
        self,
        project_id_or_slug: str,
        *,
        issue_id: str,
        status: str,
        resolution_note: str | None = None,
    ) -> ReviewIssueSummary:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        updated = repo.decide_review_issue(
            issue_id=issue_id,
            status=status,
            resolution_note=resolution_note,
        )
        return ReviewIssueSummary(**updated)

    def decide_final_approval(
        self,
        project_id_or_slug: str,
        *,
        decision: Literal["approved", "rejected"],
        expected_manuscript_hash: str,
        note: str | None = None,
    ) -> ApprovalRecord:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        current_hash = repo.compute_current_manuscript_hash()
        if current_hash != expected_manuscript_hash:
            # Ensure stale hash check raises StaleApprovalError cleanly
            run_id = repo.ensure_manuscript_run()
            pending = repo.create_or_get_pending_approval(
                run_id=run_id,
                kind=ApprovalKind.FINAL_MANUSCRIPT,
                target_hash=current_hash,
            )
            return repo.decide_approval(
                run_id=pending.run_id,
                approval_id=pending.approval_id,
                decision=decision,
                expected_target_hash=expected_manuscript_hash,
                note=note,
            )

        open_blocking = [
            i
            for i in repo.list_review_issues(include_stale=False)
            if i["status"] == "open" and i["severity"] in {"critical", "major"}
        ]
        if decision == "approved" and open_blocking:
            raise ValidationError(
                f"Cannot grant FINAL_MANUSCRIPT approval while {len(open_blocking)} open critical/major review issues remain.",
                code="open_review_issues_block_approval",
            )
        run_id = repo.ensure_manuscript_run()
        pending = repo.create_or_get_pending_approval(
            run_id=run_id,
            kind=ApprovalKind.FINAL_MANUSCRIPT,
            target_hash=current_hash,
        )
        return repo.decide_approval(
            run_id=pending.run_id,
            approval_id=pending.approval_id,
            decision=decision,
            expected_target_hash=expected_manuscript_hash,
            note=note,
        )

    def export_bundle(
        self,
        project_id_or_slug: str,
        *,
        title: str,
        mode: Literal["draft", "verified"] = "verified",
        compile_pdf: bool = True,
    ) -> ExportBundleResponse:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        res = export_manuscript_bundle(
            project_root=project_root,
            repo=repo,
            title=title,
            mode=mode,
            compile_pdf=compile_pdf,
        )
        return ExportBundleResponse(**res.model_dump())
