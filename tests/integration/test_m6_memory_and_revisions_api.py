"""Integration tests for M6 Mnemosyne API, snapshot revision across service restart, policy lab & CLI."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from aether.api.app import create_app
from aether.cli import app as cli_app
from aether.config.settings import Settings
from aether.services.projects import ProjectService
from aether.services.runs import RunService


def test_m6_api_revision_restart_concurrency_and_policy_lifecycle(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AETHER_DATA_ROOT", str(tmp_path / "projects"))
    settings = Settings(data_root=tmp_path / "projects")
    ProjectService(settings, repo_root=tmp_path).create_project(
        slug="m6-api",
        display_name="M6 Mnemosyne Project",
        objective="Test end-to-end Mnemosyne revision, recall, and policy approval flows",
    )
    RunService(settings, repo_root=tmp_path).setup_sample_workspace("m6-api")

    token_val = "test-only-m6-boot"  # noqa: S105

    def make_client() -> tuple[TestClient, dict[str, str]]:
        app = create_app(settings, bootstrap_token=token_val, repo_root=tmp_path)
        cl = TestClient(app)
        boot = cl.post(
            "/api/v1/auth/bootstrap",
            json={"bootstrap_token": token_val},
            headers={"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"},
        )
        assert boot.status_code == 200
        return cl, {
            "Host": "127.0.0.1:8765",
            "Origin": "http://127.0.0.1:8765",
            "X-CSRF-Token": boot.json()["csrf_token"],
        }

    client1, hdrs1 = make_client()
    # Save v1 section -> create baseline snapshot
    s1 = client1.put(
        "/api/v1/projects/m6-api/manuscript/sections/results",
        json={
            "section_kind": "results",
            "title": "Experimental Results",
            "is_synthetic": True,
            "blocks": [
                {"block_id": "h1", "kind": "heading", "level": 1, "text": "Results v1"},
                {"block_id": "p1", "kind": "paragraph", "runs": [{"kind": "text", "text": "Initial baseline variance prose."}]},
                {"block_id": "l1", "kind": "limitation", "text": "Synthetic calibration scope."},
            ],
            "expected_revision_id": None,
            "check_concurrency": True,
        },
        headers=hdrs1,
    )
    assert s1.status_code == 200, s1.text
    rev_v1 = s1.json()["revision_id"]

    snap1 = client1.post(
        "/api/v1/projects/m6-api/memory/snapshots",
        json={"branch_name": "main"},
        headers=hdrs1,
    )
    assert snap1.status_code == 201, snap1.text
    snap1_id = snap1.json()["snapshot_id"]

    # Simulate process restart with fresh create_app() + TestClient
    client2, hdrs2 = make_client()

    # Plan revision from snap1 (triggers mandatory graph memory recall)
    req_res = client2.post(
        "/api/v1/projects/m6-api/memory/revisions/request",
        json={
            "base_snapshot_id": snap1_id,
            "request_text": "Clarify variance interpretation bounds and add calibration scope.",
            "target_section_ids": ["results"],
            "expected_main_head_id": snap1_id,
        },
        headers=hdrs2,
    )
    assert req_res.status_code == 201, req_res.text
    req_id = req_res.json()["request_id"]
    assert req_res.json()["memory_context"]["status"] == "ready"

    # Candidate v2 -> reject -> Candidate v3 -> approve exact hash & CAS promote main branch
    cand_v2 = client2.post(
        "/api/v1/projects/m6-api/memory/revisions/candidate",
        json={
            "request_id": req_id,
            "section_id": "results",
            "section_kind": "results",
            "title": "Experimental Results",
            "is_synthetic": True,
            "blocks": [
                {"block_id": "h1", "kind": "heading", "level": 1, "text": "Results v2 (rejected)"},
                {"block_id": "p1", "kind": "paragraph", "runs": [{"kind": "text", "text": "Overstated draft text."}]},
            ],
            "expected_section_revision_id": rev_v1,
        },
        headers=hdrs2,
    )
    assert cand_v2.status_code == 201
    snap_v2 = cand_v2.json()["candidate_snapshot"]
    rej = client2.post(
        "/api/v1/projects/m6-api/memory/revisions/decide",
        json={
            "candidate_snapshot_id": snap_v2["snapshot_id"],
            "decision": "rejected",
            "expected_snapshot_hash": snap_v2["snapshot_hash"],
            "note": "Rejected missing LimitationBlock",
        },
        headers=hdrs2,
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"

    cand_v3 = client2.post(
        "/api/v1/projects/m6-api/memory/revisions/candidate",
        json={
            "request_id": req_id,
            "section_id": "results",
            "section_kind": "results",
            "title": "Experimental Results",
            "is_synthetic": True,
            "blocks": [
                {"block_id": "h1", "kind": "heading", "level": 1, "text": "Results v3 (revised)"},
                {"block_id": "p1", "kind": "paragraph", "runs": [{"kind": "text", "text": "Calibrated bounded variance prose."}]},
                {"block_id": "l1", "kind": "limitation", "text": "Scoped to synthetic calibration sessions."},
            ],
        },
        headers=hdrs2,
    )
    assert cand_v3.status_code == 201
    snap_v3 = cand_v3.json()["candidate_snapshot"]
    assert "results" in cand_v3.json()["diff"]["changed_sections"]

    # Concurrent stale head check fails 409 before exact head succeeds
    conflict_app = client2.post(
        "/api/v1/projects/m6-api/memory/revisions/decide",
        json={
            "candidate_snapshot_id": snap_v3["snapshot_id"],
            "decision": "approved",
            "expected_snapshot_hash": snap_v3["snapshot_hash"],
            "expected_main_head_id": "stale-head-id",
        },
        headers=hdrs2,
    )
    assert conflict_app.status_code == 409

    good_app = client2.post(
        "/api/v1/projects/m6-api/memory/revisions/decide",
        json={
            "candidate_snapshot_id": snap_v3["snapshot_id"],
            "decision": "approved",
            "expected_snapshot_hash": snap_v3["snapshot_hash"],
            "expected_main_head_id": snap1_id,
            "note": "Accepted calibrated v3",
        },
        headers=hdrs2,
    )
    assert good_app.status_code == 200
    assert good_app.json()["status"] == "approved"

    # Feedback + Lesson + Policy Propose -> Evaluate -> Activate -> Rollback -> Obsidian export
    fb = client2.post(
        "/api/v1/projects/m6-api/memory/feedback",
        json={
            "target_kind": "ManuscriptSnapshot",
            "target_id": snap_v3["snapshot_id"],
            "category": "scientific_correction",
            "decision": "accepted",
            "notes": "Qualified calibration scope resolved prior ambiguity.",
        },
        headers=hdrs2,
    )
    assert fb.status_code == 201

    les = client2.post(
        "/api/v1/projects/m6-api/memory/lessons",
        json={
            "task_family": "writing",
            "category": "limitations",
            "lesson_text": "Always bind calibration scope explicitly inside LimitationBlock.",
            "scope": "project",
        },
        headers=hdrs2,
    )
    assert les.status_code == 201

    pol = client2.post(
        "/api/v1/projects/m6-api/memory/policies",
        json={
            "config": {
                "dense_candidates": 45,
                "lexical_candidates": 35,
                "final_chunks": 10,
                "max_retrieval_rounds": 2,
                "query_expansion": "decompose_by_method_and_limitations",
                "review_checklists": ["distinguish_motion_from_occupancy", "verify_synthetic_disclosure", "require_limitation_block"],
            }
        },
        headers=hdrs2,
    )
    assert pol.status_code == 201
    cand_pol_id = pol.json()["policy_version_id"]
    cand_pol_hash = pol.json()["policy_hash"]

    ev_pol = client2.post(
        "/api/v1/projects/m6-api/memory/policies/evaluate",
        json={"candidate_policy_id": cand_pol_id},
        headers=hdrs2,
    )
    assert ev_pol.status_code == 200
    assert ev_pol.json()["verdict"] == "eligible"

    act_pol = client2.post(
        "/api/v1/projects/m6-api/memory/policies/activate",
        json={"candidate_policy_id": cand_pol_id, "expected_policy_hash": cand_pol_hash},
        headers=hdrs2,
    )
    assert act_pol.status_code == 200
    assert act_pol.json()["active_policy_id"] == cand_pol_id

    vault = client2.post("/api/v1/projects/m6-api/memory/vault/export", headers=hdrs2)
    assert vault.status_code == 200
    assert vault.json()["file_count"] >= 2

    graph = client2.get("/api/v1/projects/m6-api/memory/graph", headers={"Host": "127.0.0.1:8765"})
    assert graph.status_code == 200
    assert len(graph.json()["nodes"]) >= 3

    # CLI integration checks
    runner = CliRunner()
    for args in (
        ["memory", "status", "--project", "m6-api", "--json"],
        ["memory", "rebuild", "--project", "m6-api", "--json"],
        ["memory", "export-obsidian", "--project", "m6-api", "--json"],
        ["revisions", "list", "--project", "m6-api", "--json"],
        ["revisions", "compare", "--project", "m6-api", "--old", snap1_id, "--new", snap_v3["snapshot_id"], "--json"],
        ["policy", "rollback", "--project", "m6-api", "--target", "pol-v1-baseline", "--json"],
    ):
        res = runner.invoke(cli_app, args)
        assert res.exit_code == 0, f"CLI {args} failed: {res.stdout}"
