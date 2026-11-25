"""AETHER Scriptorium API routes: venue ranking, exemplar verification, style RAG, originality, and rubric."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from aether.api.auth import require_csrf, require_session
from aether.domain.schemas import ApprovalRecord, StyleOverviewResponse
from aether.services.style import StyleAppService

router = APIRouter(prefix="/api/v1/projects/{project_id}/style", tags=["style"])


class VerifyExemplarBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paper_id: str = Field(min_length=1, max_length=64)
    venue_name: str = Field(min_length=2, max_length=240)
    canonical_venue_id: str | None = Field(default=None, max_length=64)
    publication_year: int | None = Field(default=None, ge=1950, le=2100)
    track_label: str = Field(default="main_track", max_length=64)
    publication_type: str = Field(default="full_research", max_length=64)
    publication_verified: bool = True
    rights_reviewed: bool = True
    local_processing_allowed: bool = True
    external_processing_allowed: bool = False


class BuildProfileBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    article_type: str = Field(default="systems_research", min_length=2, max_length=64)
    allow_limited: bool = True


class DecideProfileBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    expected_profile_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    note: str | None = Field(default=None, max_length=1000)


class StyleReviewBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile_version_id: str | None = Field(default=None, max_length=64)


@router.get("/overview", response_model=StyleOverviewResponse)
def get_style_overview(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> StyleOverviewResponse:
    svc: StyleAppService = request.app.state.style_service
    return svc.get_overview(project_id)


@router.get("/rankings/verify")
def verify_venue_ranking(
    request: Request,
    project_id: str,
    venue_name: str = Query(min_length=2, max_length=240),
    track_label: str = Query(default="main_track", max_length=64),
    _session: Annotated[dict[str, str], Depends(require_session)] = ...,  # type: ignore[assignment]
) -> dict[str, Any]:
    _ = project_id
    svc: StyleAppService = request.app.state.style_service
    return svc.verify_venue(venue_name=venue_name, track_label=track_label)


@router.post("/exemplars/verify", status_code=status.HTTP_201_CREATED)
def verify_exemplar(
    request: Request,
    project_id: str,
    payload: VerifyExemplarBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: StyleAppService = request.app.state.style_service
    return svc.verify_exemplar(
        project_id,
        paper_id=payload.paper_id,
        venue_name=payload.venue_name,
        canonical_venue_id=payload.canonical_venue_id,
        publication_year=payload.publication_year,
        track_label=payload.track_label,
        publication_type=payload.publication_type,
        publication_verified=payload.publication_verified,
        rights_reviewed=payload.rights_reviewed,
        local_processing_allowed=payload.local_processing_allowed,
        external_processing_allowed=payload.external_processing_allowed,
    )


@router.post("/profiles/build", status_code=status.HTTP_201_CREATED)
def build_profile(
    request: Request,
    project_id: str,
    payload: BuildProfileBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: StyleAppService = request.app.state.style_service
    return svc.build_profile(
        project_id,
        article_type=payload.article_type,
        allow_limited=payload.allow_limited,
    )


@router.post("/profiles/{profile_version_id}/decide", response_model=ApprovalRecord)
def decide_profile(
    request: Request,
    project_id: str,
    profile_version_id: str,
    payload: DecideProfileBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ApprovalRecord:
    svc: StyleAppService = request.app.state.style_service
    return svc.decide_profile(
        project_id,
        profile_version_id=profile_version_id,
        decision=payload.decision,
        expected_profile_hash=payload.expected_profile_hash,
        note=payload.note,
    )


@router.get("/patterns/search")
def search_patterns(
    request: Request,
    project_id: str,
    section_role: str | None = Query(default=None, max_length=64),
    query: str | None = Query(default=None, max_length=300),
    limit: int = Query(default=5, ge=1, le=5),
    _session: Annotated[dict[str, str], Depends(require_session)] = ...,  # type: ignore[assignment]
) -> dict[str, Any]:
    svc: StyleAppService = request.app.state.style_service
    return {"items": svc.search_patterns(project_id, section_role=section_role, query=query, limit=limit)}


@router.post("/originality")
def run_originality(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: StyleAppService = request.app.state.style_service
    return svc.run_originality(project_id)


@router.post("/review")
def run_publication_style_review(
    request: Request,
    project_id: str,
    payload: StyleReviewBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: StyleAppService = request.app.state.style_service
    return svc.run_style_review(project_id, profile_version_id=payload.profile_version_id)
