"""Paper discovery, screening, acquisition, local PDF attachment, and verified PDF streaming routes."""

from __future__ import annotations

import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from aether.api.auth import require_csrf, require_session
from aether.api.routes.projects import SelectedPaperCreate
from aether.domain.schemas import (
    AcquireResponse,
    DiscoverResponse,
    PaperListResponse,
    PaperRecordSummary,
    SourceSummary,
)
from aether.services.papers import PaperService

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["papers"])

ProviderName = Literal["openalex", "semantic_scholar", "crossref", "arxiv"]


def _default_providers() -> list[ProviderName]:
    return ["openalex", "semantic_scholar", "crossref", "arxiv"]


class DiscoverPapersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    queries: list[str] = Field(default_factory=list, max_length=15)
    selected_papers: list[SelectedPaperCreate] | None = None
    providers: list[ProviderName] = Field(
        default_factory=_default_providers,
        min_length=1,
        max_length=4,
    )
    limit_per_provider: int = Field(default=8, ge=1, le=25)


class RegisterManualPaperRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=500)
    doi: str | None = Field(default=None, max_length=256)
    year: int | None = Field(default=None, ge=1800, le=2100)
    authors: list[str] = Field(default_factory=list, max_length=30)
    venue: str | None = Field(default=None, max_length=300)
    user_selected: bool = True


class UpdatePaperRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_selected: bool | None = None
    status: Literal[
        "discovered",
        "included",
        "excluded",
        "ambiguous",
        "retracted_excluded",
        "retracted_pinned",
    ] | None = None
    screening_reason: str | None = Field(default=None, max_length=1000)
    retraction_override_reason: str | None = Field(default=None, max_length=1000)
    selected_candidate_index: int | None = Field(default=None, ge=0, le=20)


class AcquirePaperRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explicit_url: str | None = Field(default=None, max_length=2000)
    run_id: str | None = Field(default=None, max_length=64)


@router.get("/papers", response_model=PaperListResponse)
def list_papers(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
    status_filter: str | None = Query(default=None, alias="status", max_length=40),
    user_selected: bool | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PaperListResponse:
    svc: PaperService = request.app.state.paper_service
    return svc.list_papers(
        project_id,
        status=status_filter,
        user_selected=user_selected,
        search=search,
        limit=limit,
        offset=offset,
    )


@router.post("/papers", response_model=PaperRecordSummary, status_code=status.HTTP_201_CREATED)
def register_manual_paper(
    request: Request,
    project_id: str,
    payload: RegisterManualPaperRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> PaperRecordSummary:
    svc: PaperService = request.app.state.paper_service
    return svc.register_manual_paper(
        project_id,
        title=payload.title,
        doi=payload.doi,
        year=payload.year,
        authors=payload.authors,
        venue=payload.venue,
        user_selected=payload.user_selected,
    )


@router.post("/papers/discover", response_model=DiscoverResponse)
def discover_papers(
    request: Request,
    project_id: str,
    payload: DiscoverPapersRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> DiscoverResponse:
    svc: PaperService = request.app.state.paper_service
    sel_list = (
        [item.model_dump(exclude_none=True) for item in payload.selected_papers]
        if payload.selected_papers is not None
        else None
    )
    return svc.discover_papers(
        project_id,
        queries=[q for q in payload.queries if q.strip()] or None,
        selected_papers=sel_list,
        providers=tuple(payload.providers),
        limit_per_provider=payload.limit_per_provider,
    )


@router.get("/papers/{paper_id}", response_model=PaperRecordSummary)
def get_paper(
    request: Request,
    project_id: str,
    paper_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> PaperRecordSummary:
    svc: PaperService = request.app.state.paper_service
    return svc.get_paper(project_id, paper_id)


@router.patch("/papers/{paper_id}", response_model=PaperRecordSummary)
def update_paper(
    request: Request,
    project_id: str,
    paper_id: str,
    payload: UpdatePaperRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> PaperRecordSummary:
    svc: PaperService = request.app.state.paper_service
    return svc.update_paper(
        project_id,
        paper_id,
        user_selected=payload.user_selected,
        status=payload.status,
        screening_reason=payload.screening_reason,
        retraction_override_reason=payload.retraction_override_reason,
        selected_candidate_index=payload.selected_candidate_index,
    )


@router.post("/papers/{paper_id}/acquire", response_model=AcquireResponse)
def acquire_paper(
    request: Request,
    project_id: str,
    paper_id: str,
    payload: AcquirePaperRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> AcquireResponse:
    svc: PaperService = request.app.state.paper_service
    return svc.acquire_paper(
        project_id,
        paper_id,
        explicit_url=payload.explicit_url,
        run_id=payload.run_id,
    )


@router.post(
    "/papers/{paper_id}/upload-pdf",
    response_model=SourceSummary,
    status_code=status.HTTP_201_CREATED,
)
def upload_paper_pdf(
    request: Request,
    project_id: str,
    paper_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
    file: Annotated[UploadFile, File(...)],
) -> SourceSummary:
    svc: PaperService = request.app.state.paper_service
    return svc.attach_local_pdf(
        project_id,
        paper_id,
        filename=file.filename or "paper.pdf",
        stream=file.file,
    )


@router.get("/sources/{source_id}", response_model=SourceSummary)
def get_source_metadata(
    request: Request,
    project_id: str,
    source_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> SourceSummary:
    svc: PaperService = request.app.state.paper_service
    return svc.get_source_metadata(project_id, source_id)


@router.get("/sources/{source_id}/pdf")
def stream_source_pdf(
    request: Request,
    project_id: str,
    source_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> FileResponse:
    """Serve verified content-addressed source PDF bytes cleanly without leaking host paths."""
    svc: PaperService = request.app.state.paper_service
    _src, blob_path = svc.read_verified_source_pdf(project_id, source_id)
    safe_dl_name = re.sub(r"[^A-Za-z0-9._-]", "_", source_id)
    return FileResponse(
        path=blob_path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_dl_name}.pdf"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
