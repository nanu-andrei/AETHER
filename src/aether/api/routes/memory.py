"""Mnemosyne graph memory, revision ancestry, feedback, policy evaluation, and Obsidian vault routes."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from aether.api.auth import require_csrf, require_session
from aether.domain.schemas import (
    ApprovalRecord,
    GraphNeighborhoodResponse,
    GraphStatusResponse,
    MemoryOverviewResponse,
    ObsidianExportResponse,
)
from aether.manuscript.schema import SectionBlock
from aether.memory.models import MemoryContext, PolicyConfigSpec
from aether.services.memory import MemoryAppService

router = APIRouter(prefix="/api/v1/projects/{project_id}/memory", tags=["memory"])


class RecallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_section_id: str | None = Field(default=None, max_length=64)
    query: str | None = Field(default=None, max_length=500)


class CreateSnapshotRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branch_name: str = Field(default="main", min_length=1, max_length=64)


class RevisionRequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_snapshot_id: str = Field(min_length=1, max_length=64)
    request_text: str = Field(min_length=5, max_length=4000)
    target_section_ids: list[str] = Field(min_length=1, max_length=10)
    expected_main_head_id: str | None = Field(default=None, max_length=64)


class ApplyCandidateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=1, max_length=64)
    section_id: str = Field(min_length=1, max_length=64)
    section_kind: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=240)
    blocks: list[SectionBlock] = Field(min_length=1)
    is_synthetic: bool = False
    expected_section_revision_id: str | None = Field(default=None, max_length=64)


class DecideCandidateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_snapshot_id: str = Field(min_length=1, max_length=64)
    decision: Literal["approved", "rejected"]
    expected_snapshot_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    expected_main_head_id: str | None = Field(default=None, max_length=64)
    note: str | None = Field(default=None, max_length=1000)


class RecordFeedbackBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_kind: Literal["ManuscriptSnapshot", "SectionRevision", "ReviewIssue", "Decision"]
    target_id: str = Field(min_length=1, max_length=64)
    category: str = Field(min_length=2, max_length=80)
    decision: str = Field(min_length=2, max_length=64)
    notes: str = Field(min_length=4, max_length=2000)


class ProposeLessonBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_family: str = Field(min_length=2, max_length=80)
    category: str = Field(min_length=2, max_length=80)
    lesson_text: str = Field(min_length=8, max_length=2000)
    applicability: dict[str, Any] = Field(default_factory=dict)
    risk: Literal["low", "medium", "high"] = "low"
    scope: Literal["project", "shared_sanitized"] = "project"


class ProposePolicyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config: PolicyConfigSpec
    parent_policy_id: str | None = Field(default=None, max_length=64)


class EvaluatePolicyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_policy_id: str = Field(min_length=1, max_length=64)
    baseline_policy_id: str | None = Field(default=None, max_length=64)


class ActivatePolicyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_policy_id: str = Field(min_length=1, max_length=64)
    expected_policy_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    note: str | None = Field(default=None, max_length=1000)


class RollbackPolicyBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_policy_id: str = Field(min_length=1, max_length=64)
    reason: str = Field(default="Human-triggered safe policy rollback", min_length=4, max_length=500)


@router.get("/overview", response_model=MemoryOverviewResponse)
def get_memory_overview(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> MemoryOverviewResponse:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.get_overview(project_id)


@router.get("/status", response_model=GraphStatusResponse)
def get_memory_status(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> GraphStatusResponse:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.get_status(project_id)


@router.post("/rebuild", response_model=GraphStatusResponse)
def rebuild_memory_graph(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> GraphStatusResponse:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.get_status(project_id, force_rebuild=True)


@router.get("/graph", response_model=GraphNeighborhoodResponse)
def get_memory_graph(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
    root_id: str | None = Query(default=None, max_length=64),
    max_hops: int = Query(default=3, ge=1, le=4),
) -> GraphNeighborhoodResponse:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.get_neighborhood(
        project_id,
        root_ids=[root_id] if root_id else None,
        max_hops=max_hops,
    )


@router.post("/recall", response_model=MemoryContext)
def recall_memory(
    request: Request,
    project_id: str,
    payload: RecallRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> MemoryContext:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.recall(project_id, target_section_id=payload.target_section_id, query=payload.query)


@router.post("/snapshots", status_code=status.HTTP_201_CREATED)
def create_snapshot(
    request: Request,
    project_id: str,
    payload: CreateSnapshotRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.create_snapshot(project_id, branch_name=payload.branch_name)


@router.get("/snapshots/compare")
def compare_snapshot_pair(
    request: Request,
    project_id: str,
    old_snapshot_id: str = Query(min_length=1, max_length=64),
    new_snapshot_id: str = Query(min_length=1, max_length=64),
    _session: Annotated[dict[str, str], Depends(require_session)] = ...,  # type: ignore[assignment]
) -> dict[str, Any]:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.compare_snapshots(project_id, old_snapshot_id=old_snapshot_id, new_snapshot_id=new_snapshot_id)


@router.post("/revisions/request", status_code=status.HTTP_201_CREATED)
def request_revision(
    request: Request,
    project_id: str,
    payload: RevisionRequestBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.submit_revision_request(
        project_id,
        base_snapshot_id=payload.base_snapshot_id,
        request_text=payload.request_text,
        target_section_ids=payload.target_section_ids,
        expected_main_head_id=payload.expected_main_head_id,
    )


@router.post("/revisions/candidate", status_code=status.HTTP_201_CREATED)
def apply_revision_candidate(
    request: Request,
    project_id: str,
    payload: ApplyCandidateBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.apply_candidate(
        project_id,
        request_id=payload.request_id,
        section_id=payload.section_id,
        section_kind=payload.section_kind,
        title=payload.title,
        blocks=payload.blocks,
        is_synthetic=payload.is_synthetic,
        expected_section_revision_id=payload.expected_section_revision_id,
    )


@router.post("/revisions/decide", response_model=ApprovalRecord)
def decide_revision_approval(
    request: Request,
    project_id: str,
    payload: DecideCandidateBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ApprovalRecord:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.decide_candidate(
        project_id,
        candidate_snapshot_id=payload.candidate_snapshot_id,
        decision=payload.decision,
        expected_snapshot_hash=payload.expected_snapshot_hash,
        expected_main_head_id=payload.expected_main_head_id,
        note=payload.note,
    )


@router.post("/feedback", status_code=status.HTTP_201_CREATED)
def add_memory_feedback(
    request: Request,
    project_id: str,
    payload: RecordFeedbackBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.add_feedback(
        project_id,
        target_kind=payload.target_kind,
        target_id=payload.target_id,
        category=payload.category,
        decision=payload.decision,
        notes=payload.notes,
    )


@router.post("/lessons", status_code=status.HTTP_201_CREATED)
def propose_lesson(
    request: Request,
    project_id: str,
    payload: ProposeLessonBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.propose_lesson(
        project_id,
        task_family=payload.task_family,
        category=payload.category,
        lesson_text=payload.lesson_text,
        applicability=payload.applicability,
        risk=payload.risk,
        scope=payload.scope,
    )


@router.post("/policies", status_code=status.HTTP_201_CREATED)
def propose_policy(
    request: Request,
    project_id: str,
    payload: ProposePolicyBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.propose_policy(
        project_id,
        config=payload.config,
        parent_policy_id=payload.parent_policy_id,
    )


@router.post("/policies/evaluate")
def evaluate_policy(
    request: Request,
    project_id: str,
    payload: EvaluatePolicyBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.evaluate_policy(
        project_id,
        candidate_policy_id=payload.candidate_policy_id,
        baseline_policy_id=payload.baseline_policy_id,
    )


@router.post("/policies/activate")
def activate_policy(
    request: Request,
    project_id: str,
    payload: ActivatePolicyBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.activate_policy(
        project_id,
        candidate_policy_id=payload.candidate_policy_id,
        expected_policy_hash=payload.expected_policy_hash,
        note=payload.note,
    )


@router.post("/policies/rollback")
def rollback_policy(
    request: Request,
    project_id: str,
    payload: RollbackPolicyBody,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> dict[str, Any]:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.rollback_policy(
        project_id,
        target_policy_id=payload.target_policy_id,
        reason=payload.reason,
    )


@router.post("/vault/export", response_model=ObsidianExportResponse)
def export_vault(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ObsidianExportResponse:
    svc: MemoryAppService = request.app.state.memory_service
    return svc.export_vault(project_id)
