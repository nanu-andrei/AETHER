"""Manuscript authoring, figure builder, peer-review tribunal, and verified export routes."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from aether.api.auth import require_csrf, require_session
from aether.domain.schemas import (
    ApprovalRecord,
    ExportBundleResponse,
    FigureGenerateResponse,
    ManuscriptOverviewResponse,
    ManuscriptSectionDetailResponse,
    ReviewIssueSummary,
    ReviewOverviewResponse,
)
from aether.manuscript.schema import SectionBlock
from aether.services.manuscript import ManuscriptAppService

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["manuscript"])


class SaveSectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_kind: Literal[
        "abstract",
        "introduction",
        "related_work",
        "methodology",
        "results",
        "discussion",
        "conclusion",
        "limitations",
    ]
    title: str = Field(min_length=1, max_length=240)
    is_synthetic: bool = False
    blocks: list[SectionBlock] = Field(min_length=1)
    expected_revision_id: str | None = Field(default=None, max_length=64)
    check_concurrency: bool = True


class GenerateFigureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    result_ids: list[str] | None = Field(default=None, max_length=50)
    title: str = Field(default="Deterministic Experiment Metrics", min_length=3, max_length=200)


class DecideReviewIssueRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["resolved", "wont_fix"]
    resolution_note: str | None = Field(default=None, max_length=1000)


class FinalManuscriptApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    expected_manuscript_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    note: str | None = Field(default=None, max_length=1000)


class ExportBundleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(default="AETHER Research Manuscript", min_length=3, max_length=300)
    mode: Literal["draft", "verified"] = "verified"
    compile_pdf: bool = True


@router.get("/manuscript/sections", response_model=ManuscriptOverviewResponse)
def get_manuscript_overview(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> ManuscriptOverviewResponse:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    return svc.get_overview(project_id)


@router.get("/manuscript/sections/{section_id}", response_model=ManuscriptSectionDetailResponse)
def get_section_detail(
    request: Request,
    project_id: str,
    section_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> ManuscriptSectionDetailResponse:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    return svc.get_section_detail(project_id, section_id)


@router.put("/manuscript/sections/{section_id}", response_model=ManuscriptSectionDetailResponse)
def save_section(
    request: Request,
    project_id: str,
    section_id: str,
    payload: SaveSectionRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ManuscriptSectionDetailResponse:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    return svc.save_section(
        project_id,
        section_id=section_id,
        section_kind=payload.section_kind,
        title=payload.title,
        blocks=payload.blocks,
        is_synthetic=payload.is_synthetic,
        expected_revision_id=payload.expected_revision_id,
        check_concurrency=payload.check_concurrency,
    )


@router.post("/manuscript/figures", response_model=FigureGenerateResponse, status_code=status.HTTP_201_CREATED)
def generate_figure(
    request: Request,
    project_id: str,
    payload: GenerateFigureRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> FigureGenerateResponse:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    return svc.generate_figure(
        project_id,
        result_ids=payload.result_ids,
        title=payload.title,
    )


@router.get("/manuscript/figures/{artifact_id}/image")
def get_figure_image(
    request: Request,
    project_id: str,
    artifact_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> Response:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    raw, kind = svc.get_artifact_bytes(
        project_id,
        artifact_id=artifact_id,
        expected_kinds=("figure_png", "figure_svg"),
    )
    if kind == "figure_png":
        return Response(
            content=raw,
            media_type="image/png",
            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"},
        )
    # Serve SVG as attachment to prevent inline active-script evaluation in browsers
    return Response(
        content=raw,
        media_type="image/svg+xml",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="figure-{artifact_id[:8]}.svg"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/review/issues", response_model=ReviewOverviewResponse)
def get_review_overview(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> ReviewOverviewResponse:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    return svc.get_review_overview(project_id)


@router.post("/review/run", response_model=ReviewOverviewResponse)
def run_review(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ReviewOverviewResponse:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    return svc.run_review(project_id)


@router.post("/review/issues/{issue_id}", response_model=ReviewIssueSummary)
def decide_review_issue(
    request: Request,
    project_id: str,
    issue_id: str,
    payload: DecideReviewIssueRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ReviewIssueSummary:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    return svc.decide_issue(
        project_id,
        issue_id=issue_id,
        status=payload.status,
        resolution_note=payload.resolution_note,
    )


@router.post("/review/final-approval", response_model=ApprovalRecord)
def decide_final_approval(
    request: Request,
    project_id: str,
    payload: FinalManuscriptApprovalRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ApprovalRecord:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    return svc.decide_final_approval(
        project_id,
        decision=payload.decision,
        expected_manuscript_hash=payload.expected_manuscript_hash,
        note=payload.note,
    )


@router.post("/export", response_model=ExportBundleResponse, status_code=status.HTTP_201_CREATED)
def export_manuscript(
    request: Request,
    project_id: str,
    payload: ExportBundleRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ExportBundleResponse:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    return svc.export_bundle(
        project_id,
        title=payload.title,
        mode=payload.mode,
        compile_pdf=payload.compile_pdf,
    )


@router.get("/export/bundle/{artifact_id}")
def download_export_bundle(
    request: Request,
    project_id: str,
    artifact_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> Response:
    svc: ManuscriptAppService = request.app.state.manuscript_service
    raw, kind = svc.get_artifact_bytes(
        project_id,
        artifact_id=artifact_id,
        expected_kinds=("draft_export_bundle", "verified_export_bundle"),
    )
    prefix = "verified" if kind == "verified_export_bundle" else "draft"
    return Response(
        content=raw,
        media_type="application/zip",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="aether-{prefix}-{artifact_id[:8]}.zip"',
            "Cache-Control": "no-store",
        },
    )
