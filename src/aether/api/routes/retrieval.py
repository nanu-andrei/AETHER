"""Hybrid retrieval status, search, staged index rebuild, and context expansion endpoints."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from aether.api.auth import require_csrf, require_session
from aether.domain.schemas import (
    ChunkContextResponse,
    IndexRebuildResponse,
    RetrievalSearchResponse,
    RetrievalStatusResponse,
)
from aether.retrieval.service import RetrievalMode
from aether.services.retrieval import RetrievalAppService

router = APIRouter(prefix="/api/v1/projects/{project_id}/retrieval", tags=["retrieval"])


class RetrievalSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, max_length=1000)
    lane: Literal["literature", "original_work"] = "literature"
    mode: RetrievalMode = "hybrid_rerank"
    top_k: int = Field(default=10, ge=1, le=30)
    paper_id: str | None = Field(default=None, max_length=64)
    max_per_paper: int | None = Field(default=3, ge=1, le=20)
    include_suspect: bool = False


class IndexRebuildRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lane: Literal["literature", "original_work"] = "literature"
    use_docling: bool = False


@router.get("/status", response_model=RetrievalStatusResponse)
def get_retrieval_status(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> RetrievalStatusResponse:
    svc: RetrievalAppService = request.app.state.retrieval_service
    return svc.get_status(project_id)


@router.post("/search", response_model=RetrievalSearchResponse)
def search_retrieval(
    request: Request,
    project_id: str,
    payload: RetrievalSearchRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> RetrievalSearchResponse:
    svc: RetrievalAppService = request.app.state.retrieval_service
    return svc.search(
        project_id,
        query=payload.query,
        lane=payload.lane,
        mode=payload.mode,
        top_k=payload.top_k,
        paper_id=payload.paper_id,
        max_per_paper=payload.max_per_paper,
        include_suspect=payload.include_suspect,
    )


@router.post("/rebuild", response_model=IndexRebuildResponse)
def rebuild_retrieval_index(
    request: Request,
    project_id: str,
    payload: IndexRebuildRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> IndexRebuildResponse:
    svc: RetrievalAppService = request.app.state.retrieval_service
    return svc.rebuild_index(
        project_id,
        lane=payload.lane,
        use_docling=payload.use_docling,
    )


@router.get("/chunks/{chunk_id}/context", response_model=ChunkContextResponse)
def get_chunk_context(
    request: Request,
    project_id: str,
    chunk_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
    window: int = Query(default=1, ge=0, le=3),
) -> ChunkContextResponse:
    svc: RetrievalAppService = request.app.state.retrieval_service
    return svc.get_chunk_context(project_id, chunk_id, window=window)
