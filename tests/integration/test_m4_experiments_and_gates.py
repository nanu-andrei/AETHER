"""Integration tests for M4 FastAPI inventory, deterministic recipe execution, claims, and contribution gates."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from aether.api.app import create_app
from aether.config.settings import Settings
from aether.services.projects import ProjectService
from aether.services.runs import RunService


def test_m4_api_inventory_recipes_claims_matrix_and_contributions(tmp_path: Path) -> None:
    settings = Settings(data_root=tmp_path / "projects")
    ProjectService(settings, repo_root=tmp_path).create_project(
        slug="m4-lab",
        display_name="M4 Experiment Lab",
        objective="Evaluate deterministic statistical recipes and claim gates",
    )
    RunService(settings, repo_root=tmp_path).setup_sample_workspace("m4-lab")

    token_val = "test-only-m4-boot"  # noqa: S105
    app = create_app(settings, bootstrap_token=token_val, repo_root=tmp_path)
    client = TestClient(app)

    boot = client.post(
        "/api/v1/auth/bootstrap",
        json={"bootstrap_token": token_val},
        headers={"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"},
    )
    assert boot.status_code == 200
    csrf = boot.json()["csrf_token"]
    hdrs = {"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765", "X-CSRF-Token": csrf}

    inv = client.get("/api/v1/projects/m4-lab/inventory", headers={"Host": "127.0.0.1:8765"})
    assert inv.status_code == 200
    assert len(inv.json()["datasets"]) == 1
    assert inv.json()["datasets"][0]["row_count"] == 12

    desc = client.post(
        "/api/v1/projects/m4-lab/experiments/run",
        json={
            "recipe_id": "descriptive_stats_v1",
            "relative_csv_path": "original_work/synthetic_occupancy_sessions.csv",
            "params": {"value_col": "csi_variance_score", "units": "score"},
        },
        headers=hdrs,
    )
    assert desc.status_code == 201, desc.text
    result_ids = desc.json()["result_ids"]
    assert len(result_ids) == 4

    # Stage an original claim omitting 'synthetic' qualifier -> automatically marked 'qualified'
    claim_qual = client.post(
        "/api/v1/projects/m4-lab/claims/stage",
        json={
            "text": "The score mean reached 0.50 on calibration sessions.",
            "kind": "original",
            "evidence_ids": [],
            "result_ids": [result_ids[0]],
        },
        headers=hdrs,
    )
    assert claim_qual.status_code == 201
    assert claim_qual.json()["verification_state"] == "qualified"

    # Stage an original claim with 'synthetic' qualifier -> 'verified'
    claim_ver = client.post(
        "/api/v1/projects/m4-lab/claims/stage",
        json={
            "text": "In our synthetic fixture sessions, the score mean reached 0.50.",
            "kind": "original",
            "evidence_ids": [],
            "result_ids": [result_ids[0]],
        },
        headers=hdrs,
    )
    assert claim_ver.status_code == 201
    assert claim_ver.json()["verification_state"] == "verified"

    claims_list = client.get("/api/v1/projects/m4-lab/claims", headers={"Host": "127.0.0.1:8765"})
    assert claims_list.status_code == 200
    assert len(claims_list.json()["items"]) == 2

    matrix = client.get("/api/v1/projects/m4-lab/literature-matrix", headers={"Host": "127.0.0.1:8765"})
    assert matrix.status_code == 200

    # Contribution gate: stale hash rejected 409, exact hash approved 200
    contrib = client.post(
        "/api/v1/projects/m4-lab/contributions",
        json={
            "statement": "Evaluation of synthetic threshold separation under balanced sessions.",
            "kind": "evaluation",
            "evidence_ids": [],
            "result_ids": [result_ids[0]],
            "limitations": ["Synthetic dataset only; not human field data."],
            "confidence": "moderate",
        },
        headers=hdrs,
    )
    assert contrib.status_code == 201
    cid = contrib.json()["contribution_id"]
    thash = contrib.json()["target_hash"]

    bad_dec = client.post(
        f"/api/v1/projects/m4-lab/contributions/{cid}/decide",
        json={"decision": "approved", "expected_target_hash": "a" * 64},
        headers=hdrs,
    )
    assert bad_dec.status_code == 409

    ok_dec = client.post(
        f"/api/v1/projects/m4-lab/contributions/{cid}/decide",
        json={"decision": "approved", "expected_target_hash": thash, "note": "Verified bounds."},
        headers=hdrs,
    )
    assert ok_dec.status_code == 200
    assert ok_dec.json()["status"] == "approved"
