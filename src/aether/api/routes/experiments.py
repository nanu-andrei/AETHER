"""Original research inventory, deterministic recipe execution, claim verification, and novelty routes."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field

from aether.api.auth import require_csrf, require_session
from aether.domain.schemas import (
    ClaimProposal,
    ContributionSummary,
    ExperimentRunResponse,
    LiteratureMatrixEntry,
    ResearchInventoryResponse,
    StagedClaimSummary,
)
from aether.services.experiments import ExperimentAppService

router = APIRouter(prefix="/api/v1/projects/{project_id}", tags=["experiments"])


class RunRecipeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipe_id: Literal[
        "binary_detection_v1",
        "descriptive_stats_v1",
        "outlier_iqr_v1",
        "compare_groups_v1",
    ]
    relative_csv_path: str = Field(min_length=1, max_length=300)
    params: dict[str, Any] = Field(default_factory=dict)


class StagedClaimListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[StagedClaimSummary]


class LiteratureMatrixResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[LiteratureMatrixEntry]


class ProposeContributionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statement: str = Field(min_length=10, max_length=2000)
    kind: Literal["implementation", "empirical_observation", "method", "replication", "evaluation"] = "evaluation"
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)
    result_ids: list[str] = Field(default_factory=list, max_length=50)
    limitations: list[str] = Field(min_length=1, max_length=20)
    confidence: Literal["high", "moderate", "low"] = "moderate"
    run_id: str | None = Field(default=None, max_length=64)


class ContributionDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    expected_target_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    note: str | None = Field(default=None, max_length=1000)


class ContributionListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ContributionSummary]


@router.get("/inventory", response_model=ResearchInventoryResponse)
def get_research_inventory(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> ResearchInventoryResponse:
    svc: ExperimentAppService = request.app.state.experiment_service
    return svc.get_inventory(project_id)


@router.post("/experiments/run", response_model=ExperimentRunResponse, status_code=status.HTTP_201_CREATED)
def run_experiment_recipe(
    request: Request,
    project_id: str,
    payload: RunRecipeRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ExperimentRunResponse:
    svc: ExperimentAppService = request.app.state.experiment_service
    return svc.run_recipe(
        project_id,
        recipe_id=payload.recipe_id,
        relative_csv_path=payload.relative_csv_path,
        params=payload.params,
    )


@router.get("/claims", response_model=StagedClaimListResponse)
def list_staged_claims(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
    verification_state: str | None = Query(default=None, max_length=40),
) -> StagedClaimListResponse:
    svc: ExperimentAppService = request.app.state.experiment_service
    return StagedClaimListResponse(
        items=svc.list_staged_claims(project_id, verification_state=verification_state)
    )


@router.post("/claims/stage", response_model=StagedClaimSummary, status_code=status.HTTP_201_CREATED)
def stage_and_verify_claim(
    request: Request,
    project_id: str,
    payload: ClaimProposal,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> StagedClaimSummary:
    svc: ExperimentAppService = request.app.state.experiment_service
    return svc.stage_claim(project_id, payload)


@router.get("/literature-matrix", response_model=LiteratureMatrixResponse)
def get_literature_matrix(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> LiteratureMatrixResponse:
    svc: ExperimentAppService = request.app.state.experiment_service
    return LiteratureMatrixResponse(items=svc.get_literature_matrix(project_id))


@router.get("/contributions", response_model=ContributionListResponse)
def list_contributions(
    request: Request,
    project_id: str,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> ContributionListResponse:
    svc: ExperimentAppService = request.app.state.experiment_service
    return ContributionListResponse(items=svc.list_contributions(project_id))


@router.post("/contributions", response_model=ContributionSummary, status_code=status.HTTP_201_CREATED)
def propose_contribution(
    request: Request,
    project_id: str,
    payload: ProposeContributionRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ContributionSummary:
    svc: ExperimentAppService = request.app.state.experiment_service
    return svc.propose_contribution(
        project_id,
        statement=payload.statement,
        kind=payload.kind,
        evidence_ids=payload.evidence_ids,
        result_ids=payload.result_ids,
        limitations=payload.limitations,
        confidence=payload.confidence,
        run_id=payload.run_id,
    )


@router.post("/contributions/{contribution_id}/decide", response_model=ContributionSummary)
def decide_contribution(
    request: Request,
    project_id: str,
    contribution_id: str,
    payload: ContributionDecisionRequest,
    _session: Annotated[dict[str, str], Depends(require_csrf)],
) -> ContributionSummary:
    svc: ExperimentAppService = request.app.state.experiment_service
    return svc.decide_contribution(
        project_id,
        contribution_id=contribution_id,
        decision=payload.decision,
        expected_target_hash=payload.expected_target_hash,
        note=payload.note,
    )
