"""Integration tests for M7 AETHER Scriptorium REST endpoints and CLI commands."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from aether.api.app import create_app
from aether.cli import app as cli_app
from aether.config.settings import Settings
from aether.services.projects import ProjectService
from aether.services.runs import RunService


def test_m7_style_api_endpoints_and_cli_commands(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AETHER_DATA_ROOT", str(tmp_path / "projects"))
    settings = Settings(data_root=tmp_path / "projects")
    ProjectService(settings, repo_root=tmp_path).create_project(
        slug="m7-api",
        display_name="M7 Scriptorium API",
        objective="Verify M7 ranked venue API, profile approval, originality & style rubric",
    )
    RunService(settings, repo_root=tmp_path).setup_sample_workspace("m7-api")

    token_val = "test-only-m7-boot"  # noqa: S105
    app = create_app(settings, bootstrap_token=token_val, repo_root=tmp_path)
    client = TestClient(app)
    boot = client.post(
        "/api/v1/auth/bootstrap",
        json={"bootstrap_token": token_val},
        headers={"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"},
    )
    assert boot.status_code == 200
    hdrs = {
        "Host": "127.0.0.1:8765",
        "Origin": "http://127.0.0.1:8765",
        "X-CSRF-Token": boot.json()["csrf_token"],
    }

    ov = client.get("/api/v1/projects/m7-api/style/overview", headers={"Host": "127.0.0.1:8765"})
    assert ov.status_code == 200
    assert ov.json()["ranking_snapshot_id"] == "ICORE2026"
    assert len(ov.json()["venues"]) >= 8

    # Venue verification: main track A* vs workshop rejected
    rk_ok = client.get(
        "/api/v1/projects/m7-api/style/rankings/verify",
        params={"venue_name": "MobiCom", "track_label": "main_track"},
        headers={"Host": "127.0.0.1:8765"},
    )
    assert rk_ok.status_code == 200
    assert rk_ok.json()["rank"] == "A*"
    assert rk_ok.json()["eligible_tier"] is True

    rk_ws = client.get(
        "/api/v1/projects/m7-api/style/rankings/verify",
        params={"venue_name": "MobiCom Workshop"},
        headers={"Host": "127.0.0.1:8765"},
    )
    assert rk_ws.status_code == 200
    assert rk_ws.json()["eligible_tier"] is False

    # Register offline paper and mark as rejected workshop exemplar vs valid MobiCom unverified fulltext
    p_reg = client.post(
        "/api/v1/projects/m7-api/papers",
        json={"title": "Workshop Demo Paper", "year": 2024, "authors": ["A. Author"], "venue": "MobiCom Workshop"},
        headers=hdrs,
    )
    assert p_reg.status_code == 201
    paper_id = p_reg.json()["paper_id"]

    ex_ws = client.post(
        "/api/v1/projects/m7-api/style/exemplars/verify",
        json={"paper_id": paper_id, "venue_name": "MobiCom Workshop", "publication_year": 2024},
        headers=hdrs,
    )
    assert ex_ws.status_code == 201
    assert ex_ws.json()["eligibility_status"] == "rejected"

    # Build uncalibrated generic WritingProfile, approve via exact hash, search Style RAG & save section
    prof = client.post(
        "/api/v1/projects/m7-api/style/profiles/build",
        json={"article_type": "systems_research", "allow_limited": True},
        headers=hdrs,
    )
    assert prof.status_code == 201
    assert prof.json()["calibration_state"] == "uncalibrated"
    p_id = prof.json()["profile_version_id"]
    p_hash = prof.json()["profile_hash"]

    dec = client.post(
        f"/api/v1/projects/m7-api/style/profiles/{p_id}/decide",
        json={"decision": "approved", "expected_profile_hash": p_hash, "note": "Generic drafting approved"},
        headers=hdrs,
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "approved"

    pats = client.get(
        "/api/v1/projects/m7-api/style/patterns/search",
        params={"section_role": "results"},
        headers={"Host": "127.0.0.1:8765"},
    )
    assert pats.status_code == 200
    assert len(pats.json()["items"]) >= 1

    sec_save = client.put(
        "/api/v1/projects/m7-api/manuscript/sections/results",
        json={
            "section_kind": "results",
            "title": "Experimental Results",
            "is_synthetic": True,
            "blocks": [
                {"block_id": "h1", "kind": "heading", "level": 1, "text": "Results"},
                {"block_id": "p1", "kind": "paragraph", "runs": [{"kind": "text", "text": "Original calibrated evaluation summary."}]},
                {"block_id": "l1", "kind": "limitation", "text": "Scoped to test fixture cohort."},
            ],
            "expected_revision_id": None,
            "check_concurrency": True,
        },
        headers=hdrs,
    )
    assert sec_save.status_code == 200

    orig = client.post("/api/v1/projects/m7-api/style/originality", headers=hdrs)
    assert orig.status_code == 200
    assert orig.json()["status"] == "clear"

    rev = client.post(
        "/api/v1/projects/m7-api/style/review",
        json={"profile_version_id": p_id},
        headers=hdrs,
    )
    assert rev.status_code == 200
    assert rev.json()["hard_failure"] is False

    # CLI commands
    runner = CliRunner()
    for args in (
        ["style", "rank-verify", "--venue", "MobiCom", "--json"],
        ["style", "build-profile", "--project", "m7-api", "--json"],
        ["style", "originality", "--project", "m7-api", "--json"],
        ["style", "review", "--project", "m7-api", "--json"],
    ):
        res = runner.invoke(cli_app, args)
        assert res.exit_code == 0, f"CLI {args} failed: {res.stdout}"
