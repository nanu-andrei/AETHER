"""Research run lifecycle, sample setup, uploads, SSE events, approvals, and artifact reads."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from aether.api.auth import require_csrf, require_session
from aether.domain.errors import ValidationError
from aether.domain.schemas import (
    ApprovalRecord,
    EvidenceSummary,
    ExperimentResultSummary,
    RunDetailResponse,
    RunSummary,
    SampleSetupResponse,
    SectionSummary,
)
from aether.domain.statuses import RunStatus
from aether.services.runs import RunService

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["runs"])

TERMINAL_RUN_STATES: frozenset[str] = frozenset(
    {
        RunStatus.COMPLETED_VERIFIED.value,
        RunStatus.COMPLETED_DRAFT.value,
        RunStatus.CANCELLED.value,
        RunStatus.FAILED.value,
    }
)


class CreateRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
    use_docling: bool = False
    simulate_quota_hold: bool = False
    pipeline_mode: Literal["vertical_slice", "full"] = "vertical_slice"
    discover_online: bool = False


class ApprovalDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: str = Field(min_length=1, max_length=64)
    decision: Literal["approved", "rejected"]
    expected_target_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    note: str | None = Field(default=None, max_length=2000)


class RunListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[RunSummary]


class ApprovalListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ApprovalRecord]


class EvidenceListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[EvidenceSummary]


class ExperimentListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ExperimentResultSummary]


class SectionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[SectionSummary]


class InputUploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    project_id: str
    kind: str
    relative_path: str
    sha256: str
    bytes: int


def _parse_cursor(last_event_id: str | None) -> int:
    if last_event_id is None or not last_event_id.strip():
        return 0
    raw = last_event_id.strip()
    if not (raw.isascii() and raw.isdigit()):
        raise ValidationError("Last-Event-ID header must be a non-negative integer", code="invalid_cursor")
    return int(raw)


@router.post("/sample", response_model=SampleSetupResponse, status_code=status.HTTP_201_CREATED)
def setup_sample_workspace(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> SampleSetupResponse:
    """Populate project workspace with explicitly-labeled synthetic PDF + CSV vertical-slice fixtures."""
    svc: RunService = request.app.state.run_service
    return svc.setup_sample_workspace(project_id)


@router.post("/inputs", response_model=InputUploadResponse, status_code=status.HTTP_201_CREATED)
def upload_project_input(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
    kind: Annotated[Literal["source_pdf", "original_csv"], Form()],
    file: Annotated[UploadFile, File()],
) -> InputUploadResponse:
    """Safely stream and validate uploaded source PDF or original CSV dataset."""
    svc: RunService = request.app.state.run_service
    res = svc.save_input_file(
        project_id,
        kind=kind,
        filename=file.filename or "upload.bin",
        stream=file.file,
    )
    return InputUploadResponse(**res)


@router.get("/runs", response_model=RunListResponse)
def list_runs(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
    limit: int = Query(default=20, ge=1, le=100),
) -> RunListResponse:
    svc: RunService = request.app.state.run_service
    return RunListResponse(items=svc.list_runs(project_id, limit=limit))


@router.post("/runs", response_model=RunSummary, status_code=status.HTTP_202_ACCEPTED)
def create_run(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
    body: CreateRunRequest | None = None,
    idempotency_key_header: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> RunSummary:
    svc: RunService = request.app.state.run_service
    cfg = body or CreateRunRequest()
    idem = cfg.idempotency_key or idempotency_key_header
    return svc.enqueue_run(
        project_id,
        idempotency_key=idem,
        use_docling=cfg.use_docling,
        simulate_quota_hold=cfg.simulate_quota_hold,
        pipeline_mode=cfg.pipeline_mode,
        discover_online=cfg.discover_online,
    )


@router.get("/runs/{run_id}", response_model=RunDetailResponse)
def get_run_detail(
    request: Request,
    project_id: str,
    run_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> RunDetailResponse:
    svc: RunService = request.app.state.run_service
    return svc.get_run_detail(project_id, run_id)


@router.post("/runs/{run_id}/pause", response_model=RunSummary)
def pause_run(
    request: Request,
    project_id: str,
    run_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> RunSummary:
    svc: RunService = request.app.state.run_service
    return svc.pause_run(project_id, run_id)


@router.post("/runs/{run_id}/resume", response_model=RunSummary, status_code=status.HTTP_202_ACCEPTED)
def resume_run(
    request: Request,
    project_id: str,
    run_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> RunSummary:
    svc: RunService = request.app.state.run_service
    return svc.resume_run(project_id, run_id)


@router.post("/runs/{run_id}/cancel", response_model=RunSummary)
def cancel_run(
    request: Request,
    project_id: str,
    run_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> RunSummary:
    svc: RunService = request.app.state.run_service
    return svc.cancel_run(project_id, run_id)


@router.get("/runs/{run_id}/approvals", response_model=ApprovalListResponse)
def list_approvals(
    request: Request,
    project_id: str,
    run_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> ApprovalListResponse:
    svc: RunService = request.app.state.run_service
    return ApprovalListResponse(items=svc.list_approvals(project_id, run_id))


@router.post("/runs/{run_id}/approvals", response_model=ApprovalRecord)
def decide_approval(
    request: Request,
    project_id: str,
    run_id: str,
    payload: ApprovalDecisionRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ApprovalRecord:
    svc: RunService = request.app.state.run_service
    return svc.decide_approval(
        project_id,
        run_id=run_id,
        approval_id=payload.approval_id,
        decision=payload.decision,
        expected_target_hash=payload.expected_target_hash,
        note=payload.note,
    )


@router.get("/runs/{run_id}/events")
async def stream_run_events(
    request: Request,
    project_id: str,
    run_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
    after: int = Query(default=0, ge=0),
    once: bool = Query(default=False),
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
) -> StreamingResponse:
    """Replay persisted run events and stream live monotonic updates over SSE."""
    svc: RunService = request.app.state.run_service
    # Validate project/run existence immediately before starting stream
    await asyncio.to_thread(svc.get_run_detail, project_id, run_id)
    cursor = max(after, _parse_cursor(last_event_id))

    async def _event_stream() -> AsyncIterator[str]:
        nonlocal cursor
        last_heartbeat = time.monotonic()
        while True:
            if await request.is_disconnected():
                break
            batch = await asyncio.to_thread(svc.list_events, project_id, run_id, after_seq=cursor, limit=100)
            for evt in batch:
                cursor = evt.seq
                body = json.dumps(evt.model_dump(mode="json"), ensure_ascii=False)
                yield f"id: {evt.seq}\nevent: update\ndata: {body}\n\n"
            if once:
                break
            detail = await asyncio.to_thread(svc.get_run_detail, project_id, run_id)
            if not batch and detail.run.status.value in TERMINAL_RUN_STATES:
                break
            if batch:
                last_heartbeat = time.monotonic()
                continue
            now_mono = time.monotonic()
            if now_mono - last_heartbeat >= 15.0:
                yield ": heartbeat\n\n"
                last_heartbeat = now_mono
            await asyncio.sleep(0.4)

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/evidence", response_model=EvidenceListResponse)
def list_evidence(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
    limit: int = Query(default=100, ge=1, le=500),
) -> EvidenceListResponse:
    svc: RunService = request.app.state.run_service
    return EvidenceListResponse(items=svc.list_evidence(project_id, limit=limit))


@router.get("/experiments", response_model=ExperimentListResponse)
def list_experiments(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
    limit: int = Query(default=100, ge=1, le=500),
) -> ExperimentListResponse:
    svc: RunService = request.app.state.run_service
    return ExperimentListResponse(items=svc.list_experiments(project_id, limit=limit))


@router.get("/sections", response_model=SectionListResponse)
def list_sections(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> SectionListResponse:
    svc: RunService = request.app.state.run_service
    return SectionListResponse(items=svc.list_sections(project_id))
