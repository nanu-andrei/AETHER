"""M10 release verification, backup/restore drill, STG-01..20/AUX-01..05/TOOL-* traceability, and benchmarks."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from aether.agents.tool_registry import TOOL_SPECS, TOOLS_BY_NAME, verify_registry_parity
from aether.config.settings import Settings
from aether.domain.errors import ConflictError, ValidationError
from aether.release.benchmarks import collect_environment_manifest, measure_performance_budgets
from aether.release.verifier import evaluate_release_bundle
from aether.services.backup import create_data_backup, restore_data_backup
from aether.services.projects import ProjectService
from aether.services.runs import RunService
from aether.workflow.registry import AUXILIARY_SKILL_SPECS, STAGE_SPECS


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def test_m10_backup_and_restore_drill_verifies_integrity_and_isolation(tmp_path: Path) -> None:
    """REL-019: consistent SQLite backup + SHA-256 & PRAGMA integrity_check restore + tamper/overwrite rejection."""
    repo_root = _repo_root()
    cfg = Settings(
        data_root=tmp_path / "source_data",
        sample_mode_allowed=True,
        allow_external_llm=False,
        _env_file=None,
    )
    proj_svc = ProjectService(cfg, repo_root=repo_root)
    created = proj_svc.create_project(
        slug="m10-backup-proj",
        display_name="M10 Backup Drill",
        objective="Verify consistent backup and non-destructive integrity restore.",
    )
    run_svc = RunService(cfg, repo_root=repo_root)
    run_svc.setup_sample_workspace(created.project_id)

    archive_path = tmp_path / "backups" / "aether-test-backup.zip"
    backup_res = create_data_backup(cfg, output_zip=archive_path, repo_root=repo_root)
    assert backup_res.file_count >= 4
    assert "m10-backup-proj" in backup_res.project_slugs
    assert archive_path.is_file()

    # Restore into empty directory succeeds and verifies SQLite PRAGMA integrity_check
    restore_dir = tmp_path / "restored_data"
    restore_res = restore_data_backup(archive_path, target_data_root=restore_dir)
    assert restore_res.restored_files == backup_res.file_count
    assert restore_res.verified_databases >= 3
    assert (restore_dir / "catalog.sqlite").is_file()
    assert (restore_dir / "m10-backup-proj" / "database" / "research.sqlite").is_file()

    # Refuses silent overwrite of non-empty directory
    with pytest.raises(ConflictError) as ow_exc:
        restore_data_backup(archive_path, target_data_root=restore_dir, allow_overwrite=False)
    assert ow_exc.value.code == "restore_target_non_empty"

    # Rejects tampered archive member digest
    tampered = tmp_path / "backups" / "tampered.zip"
    with zipfile.ZipFile(archive_path, "r") as zin, zipfile.ZipFile(tampered, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.endswith("project.yaml"):
                data = data + b"\n# tampered\n"
            zout.writestr(item.filename, data)
    with pytest.raises(ValidationError) as bad_exc:
        restore_data_backup(tampered, target_data_root=tmp_path / "tampered_out")
    assert bad_exc.value.code == "backup_digest_mismatch"


def test_m10_all_stages_aux_skills_and_tool_families_traceability() -> None:
    """REL-003 / STG-01..20 / AUX-01..05 / TOOL-*: graph reachability, skill manifests, and 113 tool contracts."""
    repo_root = _repo_root()
    summary = verify_registry_parity(repo_root / "skills")
    assert summary["stages"] == 20
    assert summary["auxiliary_skills"] == 5
    assert summary["tools"] == 113

    # Verify STG-01 .. STG-20 graph reachability from STG-01 reaches all 20 stages
    by_stage = {s.stage_id: s for s in STAGE_SPECS}
    assert set(by_stage.keys()) == {f"STG-{i:02d}" for i in range(1, 21)}
    queue = ["STG-01"]
    reachable: set[str] = set()
    while queue:
        cur = queue.pop(0)
        if cur in reachable:
            continue
        reachable.add(cur)
        for nxt in by_stage[cur].allowed_next_stages:
            if nxt not in reachable:
                queue.append(nxt)
    assert reachable == set(by_stage.keys())

    # Verify all 12 tool families are populated and every tool has bounded policy + error codes
    families = {t.family for t in TOOL_SPECS}
    expected_families = {
        "discovery",
        "acquisition",
        "parsing",
        "rag",
        "evidence",
        "experiments",
        "writing",
        "verification",
        "export",
        "memory",
        "style",
        "infra",
    }
    assert families == expected_families
    for spec in TOOL_SPECS:
        assert spec.timeout_seconds > 0
        assert spec.error_codes
        if spec.family in {"acquisition", "parsing"}:
            assert spec.llm_visible is False, f"{spec.name} should stay deterministic/hidden from LLM"

    assert len(AUXILIARY_SKILL_SPECS) == 5
    assert set(TOOLS_BY_NAME.keys()) == {t.name for t in TOOL_SPECS}

    # Verify documentation, backup script, release script, and component manifest exist on disk
    for rel in (
        "README.md",
        "docs/USER_GUIDE.md",
        "docs/acceptance/TRACEABILITY.md",
        "docs/acceptance/VISUAL_REVIEW.md",
        "web/docs/component-sources.json",
        "scripts/backup.ps1",
        "scripts/verify-release.ps1",
    ):
        assert (repo_root / rel).is_file(), f"Missing required release artifact: {rel}"


def test_m10_performance_budgets_and_honest_release_evaluator(tmp_path: Path) -> None:
    """REL-017 & REL-020: verify local budgets and strict AND release evaluator behavior on JUnit inputs."""
    repo_root = _repo_root()
    env_manifest = collect_environment_manifest(repo_root)
    assert env_manifest["local_ready"] is True

    perf = measure_performance_budgets(repo_root)
    assert perf["health_p95_ms"] < 500.0
    assert perf["graph_sla_passed"] is True
    assert perf["graph_10k_50k_p95_ms"] <= 300.0
    if (repo_root / "web" / "out" / "index.html").is_file():
        assert perf["web_bundle_budget_passed"] is True

    # Build a self-contained bundle with passing synthetic JUnit XML + security/startup metadata
    bundle_dir = tmp_path / "release_bundle"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    junit_xml = '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" tests="84" failures="0" errors="0" skipped="0"/></testsuites>'
    (bundle_dir / "backend.xml").write_text(junit_xml, encoding="utf-8")
    (bundle_dir / "browser.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pw" tests="9" failures="0" errors="0" skipped="0"/></testsuites>',
        encoding="utf-8",
    )
    (bundle_dir / "coverage.xml").write_text('<coverage line-rate="0.88" branch-rate="0.82"/>', encoding="utf-8")
    (bundle_dir / "dependency-security.json").write_text(json.dumps({"pip_check_exit": 0}), encoding="utf-8")
    (bundle_dir / "startup-clean-install.json").write_text(json.dumps({"startup_ms": 1500.0}), encoding="utf-8")

    summary = evaluate_release_bundle(repo_root=repo_root, bundle_dir=bundle_dir, update_ledger_json=False)
    assert summary["required_count"] == 78
    assert summary["failed_ids"] == []
    assert "REL-004" in summary["not_run_ids"]
    assert "REL-005" in summary["not_run_ids"]

    # With live.xml passing, only compiler-dependent REL-011 (and REL-020) remain honestly BLOCKED on hosts lacking TeX
    (bundle_dir / "live.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="live" tests="3" failures="0" errors="0" skipped="0"/></testsuites>',
        encoding="utf-8",
    )
    summary_with_live = evaluate_release_bundle(repo_root=repo_root, bundle_dir=bundle_dir, update_ledger_json=False)
    assert summary_with_live["not_run_ids"] == []
    assert summary_with_live["failed_ids"] == []
    if env_manifest["tex_compiler"] is None:
        assert summary_with_live["ready"] is False
        assert "REL-011" in summary_with_live["blocked_ids"]
        assert "REL-020" in summary_with_live["blocked_ids"]
    else:
        assert "REL-011" not in summary_with_live["blocked_ids"]
