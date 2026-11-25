"""Application service for original research ingestion, deterministic recipes, claims, and contributions."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from aether.config.settings import Settings
from aether.domain.errors import ValidationError
from aether.domain.schemas import (
    ClaimProposal,
    CodeInventoryItem,
    ContributionSummary,
    DatasetColumnItem,
    DatasetInventoryItem,
    ExperimentResultSummary,
    ExperimentRunResponse,
    LiteratureMatrixEntry,
    ResearchInventoryResponse,
    StagedClaimSummary,
)
from aether.evidence.verification import (
    build_literature_comparison_matrix,
    propose_contribution_statement,
    verify_and_stage_claim,
)
from aether.experiments.ingestion import scan_research_inventory
from aether.experiments.runner import run_whitelisted_recipe
from aether.storage.repositories import CatalogRepository, ProjectRepository


class ExperimentAppService:
    """Shared deterministic research inventory, recipe runner, claim verification, and novelty service."""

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

    def get_inventory(self, project_id_or_slug: str, *, register_sources: bool = True) -> ResearchInventoryResponse:
        project_id, project_root, repo = self._resolve_project(project_id_or_slug)
        inv = scan_research_inventory(
            project_id=project_id,
            project_root=project_root,
            repo=repo,
            register_sources=register_sources,
        )
        return ResearchInventoryResponse(
            project_id=project_id,
            code_files=tuple(
                CodeInventoryItem(**cf.model_dump()) for cf in inv.code_files
            ),
            datasets=tuple(
                DatasetInventoryItem(
                    relative_path=ds.relative_path,
                    sha256=ds.sha256,
                    bytes=ds.bytes,
                    row_count=ds.row_count,
                    columns=tuple(DatasetColumnItem(**c.model_dump()) for c in ds.columns),
                    pii_flagged_columns=ds.pii_flagged_columns,
                    source_id=ds.source_id,
                )
                for ds in inv.datasets
            ),
            experiment_logs=inv.experiment_logs,
            sensitivity_flags=inv.sensitivity_flags,
            missing_metadata=inv.missing_metadata,
        )

    def run_recipe(
        self,
        project_id_or_slug: str,
        *,
        recipe_id: str,
        relative_csv_path: str,
        params: dict[str, Any] | None = None,
    ) -> ExperimentRunResponse:
        project_id, project_root, repo = self._resolve_project(project_id_or_slug)
        is_synthetic = (project_root / "sources" / "sample_manifest.json").is_file()
        try:
            executed = run_whitelisted_recipe(
                recipe_id=recipe_id,
                project_root=project_root,
                relative_csv_path=relative_csv_path,
                params_dict=params,
                is_synthetic=is_synthetic,
            )
        except (FileNotFoundError, ValueError) as exc:
            raise ValidationError(str(exc), code="invalid_experiment_input") from exc

        exp_id, result_ids = repo.record_experiment_and_results(
            recipe_id=executed.recipe_id,
            dataset_manifest_hash=executed.dataset_manifest_hash,
            recipe_hash=executed.recipe_hash,
            params=executed.params,
            environment=executed.environment,
            metrics=executed.metrics,
        )
        all_results = repo.list_experiment_results(limit=200)
        created_rows = [
            ExperimentResultSummary(
                result_id=str(r["result_id"]),
                experiment_id=str(r["experiment_id"]),
                recipe_id=str(r["recipe_id"]),
                dataset_manifest_hash=str(r["dataset_manifest_hash"]),
                recipe_hash=str(r["recipe_hash"]),
                metric=str(r["metric"]),
                value=json.loads(str(r["value_json"])),
                units=str(r["units"]),
                uncertainty=(
                    json.loads(str(r["uncertainty_json"])) if r["uncertainty_json"] is not None else None
                ),
                limitations=[str(lim) for lim in json.loads(str(r["limitations_json"]))],
                created_at=datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00")),
            )
            for r in all_results
            if str(r["experiment_id"]) == exp_id
        ]
        return ExperimentRunResponse(
            project_id=project_id,
            experiment_id=exp_id,
            recipe_id=executed.recipe_id,
            recipe_hash=executed.recipe_hash,
            dataset_manifest_hash=executed.dataset_manifest_hash,
            result_ids=tuple(result_ids),
            metrics=tuple(created_rows),
            raw_output=executed.raw_output,
        )

    def stage_claim(self, project_id_or_slug: str, proposal: ClaimProposal) -> StagedClaimSummary:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        res = verify_and_stage_claim(repo=repo, proposal=proposal)
        return StagedClaimSummary(
            claim_id=res.claim_id,
            text=res.text,
            claim_type=res.claim_type,
            verification_state=res.verification_state,
            evidence_ids=res.evidence_ids,
            result_ids=res.result_ids,
            contradicting_evidence_ids=res.contradicting_evidence_ids,
            uncertainty=res.uncertainty,
            rationale=res.rationale,
        )

    def list_staged_claims(
        self,
        project_id_or_slug: str,
        *,
        verification_state: str | None = None,
    ) -> list[StagedClaimSummary]:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        rows = repo.list_staged_claims(verification_state=verification_state)
        return [
            StagedClaimSummary(
                claim_id=r["claim_id"],
                text=r["text"],
                claim_type=r["claim_type"],
                verification_state=r["verification_state"],
                evidence_ids=tuple(r["evidence_ids"]),
                result_ids=tuple(r["result_ids"]),
                contradicting_evidence_ids=tuple(r["contradicting_evidence_ids"]),
                uncertainty=r["uncertainty"],
                rationale=r["rationale"],
            )
            for r in rows
        ]

    def get_literature_matrix(self, project_id_or_slug: str) -> list[LiteratureMatrixEntry]:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        rows = build_literature_comparison_matrix(repo)
        return [
            LiteratureMatrixEntry(**row.model_dump()) for row in rows
        ]

    def propose_contribution(
        self,
        project_id_or_slug: str,
        *,
        statement: str,
        kind: str,
        evidence_ids: list[str],
        result_ids: list[str],
        limitations: list[str],
        confidence: str = "moderate",
        run_id: str | None = None,
    ) -> ContributionSummary:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        if run_id is None:
            runs = repo.list_runs(limit=1)
            if runs:
                run_id = str(runs[0]["run_id"])
        res = propose_contribution_statement(
            repo=repo,
            statement=statement,
            kind=kind,
            evidence_ids=evidence_ids,
            result_ids=result_ids,
            limitations=limitations,
            confidence=confidence,
            run_id=run_id,
        )
        return ContributionSummary(**res.model_dump())

    def list_contributions(self, project_id_or_slug: str) -> list[ContributionSummary]:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        return [
            ContributionSummary(
                contribution_id=r["contribution_id"],
                statement=r["statement"],
                kind=r["kind"],
                evidence_ids=tuple(r["evidence_ids"]),
                result_ids=tuple(r["result_ids"]),
                limitations=tuple(r["limitations"]),
                confidence=r["confidence"],
                target_hash=r["target_hash"],
                approval_id=r["approval_id"],
                status=r["status"],
            )
            for r in repo.list_contributions()
        ]

    def decide_contribution(
        self,
        project_id_or_slug: str,
        *,
        contribution_id: str,
        decision: str,
        expected_target_hash: str,
        note: str | None = None,
    ) -> ContributionSummary:
        _pid, _root, repo = self._resolve_project(project_id_or_slug)
        r = repo.decide_contribution(
            contribution_id=contribution_id,
            decision=decision,
            expected_target_hash=expected_target_hash,
            note=note,
        )
        return ContributionSummary(
            contribution_id=r["contribution_id"],
            statement=r["statement"],
            kind=r["kind"],
            evidence_ids=tuple(r["evidence_ids"]),
            result_ids=tuple(r["result_ids"]),
            limitations=tuple(r["limitations"]),
            confidence=r["confidence"],
            target_hash=r["target_hash"],
            approval_id=r["approval_id"],
            status=r["status"],
        )
