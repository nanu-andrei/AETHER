"""End-to-end integration tests for the complete 20-stage (STG-01..STG-20) durable paper pipeline."""

from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

from pydantic import BaseModel

from aether.config.settings import Settings
from aether.services.projects import ProjectService
from aether.services.runs import RunService
from aether.storage.repositories import ProjectRepository
from aether.worker.runner import WorkerRunner
from aether.workflow.full_pipeline import (
    FULL_WORKFLOW_VERSION,
    FullPlanProposal,
    SectionNarrativeDraft,
    execute_full_paper_pipeline,
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


class _FakeGeminiAdapter:
    model_name = "gemini-2.5-flash-test"

    def invoke_structured(self, prompt: str, schema: type[BaseModel]) -> BaseModel:
        if schema is FullPlanProposal:
            return FullPlanProposal(
                research_questions=[
                    "How accurately does calibrated CSI variance separate stationary presence?",
                    "Which corridor multipath conditions trigger false positives?",
                ],
                search_queries=[
                    "Wi-Fi CSI stationary human presence calibration",
                    "indoor multipath false positives passive occupancy",
                ],
                methodology_summary="Execute deterministic binary detection, descriptive statistics, IQR outlier checks, and group comparisons.",
            )
        if schema is SectionNarrativeDraft:
            return SectionNarrativeDraft(
                introduction_lead="Passive wireless sensing requires strict separation between empirical signal metrics and documented limitations.",
                related_work_lead="Prior peer-reviewed benchmarks report high stationary precision alongside corridor multipath sensitivity.",
                methodology_lead="Every numerical claim in this draft executes through deterministic whitelisted Python recipes.",
                discussion_lead="Juxtaposing calibrated empirical accuracy against contradictory literature evidence clarifies operational bounds.",
                conclusion_lead="Auditable provenance connects immutable datasets, source spans, statistical metrics, and manuscript export.",
            )
        raise AssertionError(f"Unexpected schema passed to fake Gemini adapter: {schema!r}; prompt={prompt[:80]}")


def test_full_20_stage_sample_paper_e2e_offline(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir(parents=True)
    shutil.copytree(_repo_root() / "skills", root / "skills")
    settings = Settings(data_root=root / "data", allow_external_llm=False)

    proj_svc = ProjectService(settings, repo_root=root)
    proj = proj_svc.create_project(
        slug="m11-full-paper",
        display_name="M11 Full 20-Stage Paper",
        objective="Evaluate stationary Wi-Fi CSI occupancy variance with calibrated multipath bounds",
    )
    run_svc = RunService(settings, repo_root=root)
    run_svc.setup_sample_workspace(proj.project_id)

    enqueued = run_svc.enqueue_run(proj.project_id, pipeline_mode="full", discover_online=False)
    assert enqueued.workflow_version == FULL_WORKFLOW_VERSION

    worker = WorkerRunner(settings, repo_root=root, worker_id="test-m11-worker")
    first_pass = worker.run_once()
    assert first_pass is not None
    assert first_pass["run_status"] == "waiting_approval"
    assert first_pass["interrupted"] is True

    detail = run_svc.get_run_detail(proj.project_id, enqueued.run_id)
    succeeded_stages = {att.stage_id for att in detail.stage_attempts if att.status.value == "succeeded"}
    expected_pre_export = {f"STG-{i:02d}" for i in range(1, 20)}
    assert expected_pre_export <= succeeded_stages
    assert detail.evidence_count >= 2
    assert detail.experiment_result_count >= 9
    assert detail.section_count == 6

    pending_approvals = [
        a for a in detail.approvals if a.status == "pending" and a.kind.value == "final_manuscript"
    ]
    assert len(pending_approvals) == 1
    approval = pending_approvals[0]

    run_svc.decide_approval(
        proj.project_id,
        run_id=enqueued.run_id,
        approval_id=approval.approval_id,
        decision="approved",
        expected_target_hash=approval.target_hash,
        note="Verified full 20-stage AST sections, metrics, and figures.",
    )
    second_pass = worker.run_once()
    assert second_pass is not None
    assert second_pass["run_status"] == "completed_verified"

    final_detail = run_svc.get_run_detail(proj.project_id, enqueued.run_id)
    assert final_detail.run.status.value == "completed_verified"
    final_stages = {att.stage_id for att in final_detail.stage_attempts if att.status.value == "succeeded"}
    assert "STG-20" in final_stages

    proj_dir = Path(str(proj_svc.catalog.get_project(proj.project_id)["root"]))
    assert (proj_dir / "output" / "paper.tex").is_file()
    assert (proj_dir / "output" / "references.bib").is_file()
    assert (proj_dir / "output" / "manuscript.md").is_file()
    assert (proj_dir / "output" / "reproducibility" / "manifest.json").is_file()

    repo = ProjectRepository(proj_dir / "database" / "research.sqlite", project_id=proj.project_id)
    export_event = [e for e in final_detail.recent_events if e.type == "run.completed"][-1]
    bundle_art = repo.get_artifact(str(export_event.payload["bundle_artifact_id"]))
    bundle_zip_path = proj_dir / str(bundle_art["relative_path"])
    with zipfile.ZipFile(bundle_zip_path, "r") as zf:
        names = set(zf.namelist())
        assert "paper.tex" in names
        assert "references.bib" in names
        assert "manuscript.md" in names
        assert "reproducibility/manifest.json" in names

    vault_files = list((proj_dir / "memory" / "vault").rglob("*.md"))
    assert len(vault_files) >= 1


def test_full_20_stage_mocked_gemini_and_quota_recovery(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir(parents=True)
    shutil.copytree(_repo_root() / "skills", root / "skills")
    settings = Settings(data_root=root / "data", allow_external_llm=False, gemini_rpm=10)

    proj_svc = ProjectService(settings, repo_root=root)
    proj = proj_svc.create_project(
        slug="m11-quota-gemini",
        display_name="M11 Mocked Gemini + Quota Hold",
        objective="Benchmark calibrated CSI presence detection across multipath sessions",
    )
    run_svc = RunService(settings, repo_root=root)
    run_svc.setup_sample_workspace(proj.project_id)
    enqueued = run_svc.enqueue_run(proj.project_id, pipeline_mode="full", discover_online=False)

    proj_dir = Path(str(proj_svc.catalog.get_project(proj.project_id)["root"]))
    repo = ProjectRepository(proj_dir / "database" / "research.sqlite", project_id=proj.project_id)
    adapter = _FakeGeminiAdapter()

    # 1. Trigger quota hold at STG-10
    paused = execute_full_paper_pipeline(
        project_root=proj_dir,
        project_id=proj.project_id,
        run_id=enqueued.run_id,
        settings=settings,
        skills_root=root / "skills",
        simulate_quota_hold=True,
        provider_adapter=adapter,
    )
    assert "__interrupt__" in paused
    assert repo.get_run(enqueued.run_id)["status"] == "waiting_quota"

    # 2. Resume after quota clears without restarting STG-01..STG-09
    waiting_app = execute_full_paper_pipeline(
        project_root=proj_dir,
        project_id=proj.project_id,
        run_id=enqueued.run_id,
        settings=settings,
        skills_root=root / "skills",
        simulate_quota_hold=False,
        provider_adapter=adapter,
        resume_payload={"resumed": True},
    )
    assert "__interrupt__" in waiting_app
    assert repo.get_run(enqueued.run_id)["status"] == "waiting_approval"

    # 3. Approve exact manuscript hash and complete STG-20
    approvals = [
        a for a in repo.list_approvals(enqueued.run_id) if a.status == "pending" and a.kind.value == "final_manuscript"
    ]
    assert len(approvals) == 1
    app_rec = approvals[0]
    run_svc.decide_approval(
        proj.project_id,
        run_id=enqueued.run_id,
        approval_id=app_rec.approval_id,
        decision="approved",
        expected_target_hash=app_rec.target_hash,
        note="Approved resumed full pipeline.",
    )
    finished = execute_full_paper_pipeline(
        project_root=proj_dir,
        project_id=proj.project_id,
        run_id=enqueued.run_id,
        settings=settings,
        skills_root=root / "skills",
        simulate_quota_hold=False,
        provider_adapter=adapter,
        resume_payload={"decision": "approved", "target_hash": app_rec.target_hash},
    )
    assert finished["outcome"] == "succeeded"
    assert repo.get_run(enqueued.run_id)["status"] == "completed_verified"
