"""Application service for paper discovery, screening, resolution, acquisition, and source PDF reads."""

from __future__ import annotations

from pathlib import Path
from typing import Any, BinaryIO

import httpx

from aether.academic.identity import normalize_doi, normalize_title
from aether.academic.pipeline import AcademicPipeline
from aether.config.project_config import SelectedPaperInput, load_project_config
from aether.config.settings import Settings
from aether.domain.errors import SecurityBoundaryError, ValidationError
from aether.domain.ids import sha256_bytes
from aether.domain.schemas import (
    AcquireResponse,
    DiscoverResponse,
    PaperListResponse,
    PaperRecordSummary,
    SourceSummary,
)
from aether.storage.blobs import verify_blob
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import CatalogRepository, ProjectRepository


class PaperService:
    """Shared service mediating UI, API, and CLI interactions with project literature."""

    def __init__(
        self,
        settings: Settings,
        *,
        repo_root: Path | None = None,
        http_client: httpx.Client | None = None,
        download_client: httpx.Client | None = None,
        dns_resolver: Any | None = None,
    ) -> None:
        self.settings = settings
        self.repo_root = (repo_root or Path.cwd()).resolve()
        self.data_root = settings.resolved_data_root(self.repo_root)
        self.catalog = CatalogRepository(self.data_root / "catalog.sqlite")
        self.pipeline = AcademicPipeline(
            settings,
            http_client=http_client,
            download_client=download_client,
            dns_resolver=dns_resolver,
        )

    def _resolve_project(self, project_id_or_slug: str) -> tuple[str, Path, ProjectRepository]:
        row = self.catalog.get_project(project_id_or_slug)
        project_id = str(row["project_id"])
        project_root = Path(str(row["root"]))
        repo = ProjectRepository(project_root / "database" / "research.sqlite", project_id=project_id)
        repo.ensure_ready()
        return project_id, project_root, repo

    def list_papers(
        self,
        project_id_or_slug: str,
        *,
        status: str | None = None,
        user_selected: bool | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaperListResponse:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        items, total = repo.list_papers(
            status=status,
            user_selected=user_selected,
            search=search,
            limit=limit,
            offset=offset,
        )
        return PaperListResponse(items=tuple(items), total=total, limit=limit, offset=offset)

    def get_paper(self, project_id_or_slug: str, paper_id: str) -> PaperRecordSummary:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        return repo.get_paper(paper_id)

    def discover_papers(
        self,
        project_id_or_slug: str,
        *,
        queries: list[str] | None = None,
        selected_papers: list[dict[str, Any]] | None = None,
        providers: tuple[str, ...] = ("openalex", "semantic_scholar", "crossref", "arxiv"),
        limit_per_provider: int = 8,
    ) -> DiscoverResponse:
        project_id, project_root, repo = self._resolve_project(project_id_or_slug)
        cfg = load_project_config(project_root / "project.yaml")
        parsed_selected: list[SelectedPaperInput] | None = None
        if selected_papers is not None:
            parsed_selected = [SelectedPaperInput.model_validate(item) for item in selected_papers]
        elif queries is None and not cfg.research.selected_papers:
            queries = [cfg.research.objective]

        disc_report, _screen_report, records = self.pipeline.discover_and_screen(
            project_id=project_id,
            repo=repo,
            cfg=cfg,
            queries=queries,
            selected_papers=parsed_selected,
            providers=providers,
            limit_per_provider=limit_per_provider,
        )
        resolved_sel = sum(1 for r in disc_report.selected_resolutions if r.outcome == "exact")
        ambig_sel = sum(1 for r in disc_report.selected_resolutions if r.outcome == "ambiguous")
        unres_sel = sum(1 for r in disc_report.selected_resolutions if r.outcome == "unresolved")
        return DiscoverResponse(
            project_id=project_id,
            discovered_count=len(records),
            resolved_selected_count=resolved_sel,
            ambiguous_selected_count=ambig_sel,
            unresolved_selected_count=unres_sel,
            warnings=disc_report.warnings,
            items=tuple(records),
        )

    def update_paper(
        self,
        project_id_or_slug: str,
        paper_id: str,
        *,
        user_selected: bool | None = None,
        status: str | None = None,
        screening_reason: str | None = None,
        retraction_override_reason: str | None = None,
        selected_candidate_index: int | None = None,
    ) -> PaperRecordSummary:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        resolved_cand: dict[str, Any] | None = None
        if selected_candidate_index is not None:
            current = repo.get_paper(paper_id)
            if selected_candidate_index < 0 or selected_candidate_index >= len(current.ambiguity_candidates):
                raise ValidationError(
                    f"Candidate index {selected_candidate_index} out of range",
                    code="invalid_candidate_index",
                )
            resolved_cand = dict(current.ambiguity_candidates[selected_candidate_index])

        return repo.update_paper(
            paper_id,
            user_selected=user_selected,
            status=status,
            screening_reason=screening_reason,
            retraction_override_reason=retraction_override_reason,
            resolved_candidate=resolved_cand,
        )

    def register_manual_paper(
        self,
        project_id_or_slug: str,
        *,
        title: str,
        doi: str | None = None,
        year: int | None = None,
        authors: list[str] | None = None,
        venue: str | None = None,
        user_selected: bool = True,
    ) -> PaperRecordSummary:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        norm_title = normalize_title(title)
        if not norm_title:
            raise ValidationError("Paper title must contain alphanumeric characters", code="invalid_paper_title")
        clean_doi = normalize_doi(doi)
        return repo.upsert_paper_candidate(
            normalized_doi=clean_doi,
            normalized_title=norm_title,
            display_title=title.strip(),
            year=year,
            authors=[a.strip() for a in (authors or ()) if a.strip()],
            venue=venue.strip() if venue and venue.strip() else None,
            publication_type="user_supplied",
            abstract=None,
            status="included",
            user_selected=user_selected,
            retraction_status="unknown",
            provider_id="local_user_entry",
            version_type="user_supplied",
            source_url=None,
            locations=[],
            screening_reason="Manually registered offline in Literature Vault (retraction check unknown).",
        )

    def acquire_paper(
        self,
        project_id_or_slug: str,
        paper_id: str,
        *,
        explicit_url: str | None = None,
        run_id: str | None = None,
    ) -> AcquireResponse:
        project_id, project_root, repo = self._resolve_project(project_id_or_slug)
        if run_id is None:
            runs = repo.list_runs(limit=1)
            if runs:
                run_id = str(runs[0]["run_id"])
        status_str, src, approval_id, detail = self.pipeline.acquire_paper_pdf(
            project_id=project_id,
            project_root=project_root,
            repo=repo,
            paper_id=paper_id,
            explicit_url=explicit_url,
            run_id=run_id,
        )
        return AcquireResponse(
            project_id=project_id,
            paper_id=paper_id,
            status=status_str,
            source=src,
            requires_waiver=(status_str != "acquired" and repo.get_paper(paper_id).user_selected),
            approval_id=approval_id,
            detail=detail,
        )

    def attach_local_pdf(
        self,
        project_id_or_slug: str,
        paper_id: str,
        *,
        filename: str,
        stream: BinaryIO,
        license_name: str | None = "user_supplied_local",
    ) -> SourceSummary:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        safe_name = Path(filename).name
        if not safe_name or not safe_name.lower().endswith(".pdf"):
            raise ValidationError("Local paper attachment must have a .pdf extension", code="invalid_pdf")

        chunks: list[bytes] = []
        total = 0
        max_bytes = self.settings.max_pdf_bytes
        while True:
            blk = stream.read(65536)
            if not blk:
                break
            total += len(blk)
            if total > max_bytes:
                raise ValidationError(f"Uploaded PDF exceeds max limit ({max_bytes} bytes)", code="upload_too_large")
            chunks.append(blk)
        return self.pipeline.attach_local_pdf(
            project_root=project_root,
            repo=repo,
            paper_id=paper_id,
            raw_bytes=b"".join(chunks),
            filename=safe_name,
            license_name=license_name,
        )

    def get_source_metadata(self, project_id_or_slug: str, source_id: str) -> SourceSummary:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        return repo.get_source(source_id)

    def read_verified_source_pdf(self, project_id_or_slug: str, source_id: str) -> tuple[SourceSummary, Path]:
        _pid, project_root, repo = self._resolve_project(project_id_or_slug)
        src = repo.get_source(source_id)
        if src.source_type != "pdf":
            raise ValidationError("Requested source is not a PDF document", code="not_a_pdf_source")
        blob_path = safe_resolve_under(project_root, src.relative_path)
        if blob_path.is_symlink():
            raise SecurityBoundaryError("Symlinks are forbidden for source PDFs", code="symlink_escape_rejected")
        if src.relative_path.replace("\\", "/").startswith("sources/blobs/"):
            verified = verify_blob(safe_resolve_under(project_root, "sources/blobs"), src.sha256)
            return src, verified
        if not blob_path.is_file() or sha256_bytes(blob_path.read_bytes()) != src.sha256:
            raise ValidationError("Source PDF integrity verification failed", code="corrupt_source_blob")
        return src, blob_path
