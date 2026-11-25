"""Project listing and creation endpoints."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from aether.api.auth import require_csrf, require_session
from aether.domain.ids import SLUG_RE, validate_slug
from aether.domain.schemas import ProjectSummary
from aether.services.projects import ProjectService

router = APIRouter(prefix="/api/v1", tags=["projects"])


class SelectedPaperCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=500)
    doi: str | None = Field(default=None, max_length=256)
    url: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_paper_fields(self) -> SelectedPaperCreate:
        for attr in ("title", "doi", "url"):
            val = getattr(self, attr)
            if isinstance(val, str):
                cleaned = val.strip()
                setattr(self, attr, cleaned or None)
        if not any((self.title, self.doi, self.url)):
            raise ValueError("Selected paper must specify at least one of title, doi, or url")
        if self.url is not None:
            parsed = urlsplit(self.url)
            if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc or any(c.isspace() for c in self.url):
                raise ValueError("Selected paper URL must use http:// or https://")
        return self


class CreateProjectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(pattern=SLUG_RE.pattern)
    display_name: str = Field(min_length=1, max_length=120)
    objective: str = Field(min_length=5, max_length=4000)
    language: str = Field(default="en", min_length=2, max_length=16)
    selected_papers: list[SelectedPaperCreate] = Field(default_factory=list, max_length=200)

    @field_validator("slug")
    @classmethod
    def check_slug_not_reserved(cls, value: str) -> str:
        return validate_slug(value)


class ProjectListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ProjectSummary]
    limit: int
    offset: int


@router.get("/projects", response_model=ProjectListResponse)
def list_projects(
    request: Request,
    _session: Annotated[dict[str, str], Depends(require_session)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> ProjectListResponse:
    svc: ProjectService = request.app.state.project_service
    items = svc.list_projects(limit=limit, offset=offset)
    return ProjectListResponse(items=items, limit=limit, offset=offset)


@router.post("/projects", response_model=ProjectSummary, status_code=status.HTTP_201_CREATED)
def create_project(
    request: Request,
    payload: CreateProjectRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ProjectSummary:
    svc: ProjectService = request.app.state.project_service
    return svc.create_project(
        slug=payload.slug,
        display_name=payload.display_name,
        objective=payload.objective,
        language=payload.language,
        selected_papers=[p.model_dump(exclude_none=True) for p in payload.selected_papers],
    )


@router.get("/projects/{project_id}", response_model=ProjectSummary)
def get_project(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> ProjectSummary:
    svc: ProjectService = request.app.state.project_service
    return svc.get_project(project_id)
