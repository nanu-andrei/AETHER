"""Integration tests for M5 authoring, figures, 6-perspective review, hard export gates, and CLI commands."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from aether.api.app import create_app
from aether.cli import app as cli_app
from aether.config.settings import Settings
from aether.domain.ids import new_uuid, utc_now
from aether.domain.schemas import ArtifactRecord, EvidenceRecord, Locator
from aether.services.experiments import ExperimentAppService
from aether.services.projects import ProjectService
from aether.services.retrieval import RetrievalAppService
from aether.services.runs import RunService
from aether.storage.blobs import put_blob_bytes
from aether.storage.db import db_session
from aether.storage.repositories import ProjectRepository


def test_m5_end_to_end_review_approval_and_export_gates(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AETHER_DATA_ROOT", str(tmp_path / "projects"))
    settings = Settings(data_root=tmp_path / "projects")
    proj_svc = ProjectService(settings, repo_root=tmp_path)
    proj = proj_svc.create_project(
        slug="m5-api",
        display_name="M5 Manuscript & Review",
        objective="Verify M5 authoring, review tribunal, and hard export gates",
    )
    sample = RunService(settings, repo_root=tmp_path).setup_sample_workspace("m5-api")
    project_root = Path(str(proj_svc.catalog.get_project(proj.project_id)["root"]))
    repo = ProjectRepository(project_root / "database" / "research.sqlite", project_id=proj.project_id)
    repo.ensure_ready()

    pdf_bytes = (project_root / sample.pdf_relative_path).read_bytes()
    pdf_sha, _ = put_blob_bytes(project_root / "sources" / "blobs", pdf_bytes)
    art = ArtifactRecord(
        artifact_id=new_uuid(),
        kind="pdf_source",
        relative_path=f"sources/blobs/{pdf_sha[:2]}/{pdf_sha}",
        sha256=pdf_sha,
        bytes=len(pdf_bytes),
        schema_version=1,
        producer_stage="STG-05",
        created_at=utc_now(),
    )
    repo.register_source_file(
        artifact=art,
        source_type="pdf",
        access_status="user_supplied",
        origin="synthetic:sample_paper.pdf",
        license_name="synthetic-sample",
    )
    RetrievalAppService(settings, repo_root=tmp_path).rebuild_index("m5-api")
    exp_res = ExperimentAppService(settings, repo_root=tmp_path).run_recipe(
        "m5-api",
        recipe_id="descriptive_stats_v1",
        relative_csv_path="original_work/synthetic_occupancy_sessions.csv",
        params={"value_col": "csi_variance_score", "units": "score"},
    )
    result_id = exp_res.result_ids[0]
    with db_session(repo.db_path) as conn:
        row = conn.execute(
            "SELECT chunk_id, source_id, source_hash, text FROM chunks ORDER BY rowid ASC LIMIT 1"
        ).fetchone()
    assert row is not None
    ev_id = new_uuid()
    repo.record_evidence_batch(
        [
            EvidenceRecord(
                evidence_id=ev_id,
                chunk_id=str(row["chunk_id"]),
                locator=Locator(
                    source_id=str(row["source_id"]),
                    source_hash=str(row["source_hash"]),
                    page_index=0,
                    block_id="blk-api-1",
                    start=0,
                    end=min(40, len(str(row["text"]))),
                ),
                exact_text=str(row["text"])[:40],
                relation="supports",
                status="span_verified",
            )
        ]
    )

    token_val = "test-only-m5-boot"  # noqa: S105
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

    fig_res = client.post(
        "/api/v1/projects/m5-api/manuscript/figures",
        json={"result_ids": [result_id], "title": "Variance Mean Baseline"},
        headers=hdrs,
    )
    assert fig_res.status_code == 201, fig_res.text
    png_id = fig_res.json()["png_artifact_id"]
    img_res = client.get(
        f"/api/v1/projects/m5-api/manuscript/figures/{png_id}/image",
        headers={"Host": "127.0.0.1:8765"},
    )
    assert img_res.status_code == 200
    assert img_res.headers["content-type"].startswith("image/png")
    assert img_res.content.startswith(b"\x89PNG")

    bad_save = client.put(
        "/api/v1/projects/m5-api/manuscript/sections/results",
        json={
            "section_kind": "results",
            "title": "Experimental Results",
            "is_synthetic": False,
            "blocks": [
                {"block_id": "h1", "kind": "heading", "level": 1, "text": "Experimental Results"},
                {
                    "block_id": "p1",
                    "kind": "paragraph",
                    "runs": [
                        {"kind": "text", "text": "Measured metric value is "},
                        {"kind": "result", "result_id": result_id, "format": "decimal_2"},
                        {"kind": "text", "text": "."},
                    ],
                },
            ],
            "expected_revision_id": None,
            "check_concurrency": True,
        },
        headers=hdrs,
    )
    assert bad_save.status_code == 200, bad_save.text
    rev1 = bad_save.json()["revision_id"]

    stale_save = client.put(
        "/api/v1/projects/m5-api/manuscript/sections/results",
        json={
            "section_kind": "results",
            "title": "Overwrite",
            "is_synthetic": True,
            "blocks": [{"block_id": "h1", "kind": "heading", "level": 1, "text": "Overwrite"}],
            "expected_revision_id": None,
            "check_concurrency": True,
        },
        headers=hdrs,
    )
    assert stale_save.status_code == 409

    rev_bad = client.post("/api/v1/projects/m5-api/review/run", headers=hdrs)
    assert rev_bad.status_code == 200
    assert rev_bad.json()["open_blocking_count"] >= 2
    assert rev_bad.json()["ready_for_final_approval"] is False

    blocked_exp = client.post(
        "/api/v1/projects/m5-api/export",
        json={"title": "M5 Study", "mode": "verified", "compile_pdf": False},
        headers=hdrs,
    )
    assert blocked_exp.status_code == 422

    draft_exp = client.post(
        "/api/v1/projects/m5-api/export",
        json={"title": "M5 Draft", "mode": "draft", "compile_pdf": False},
        headers=hdrs,
    )
    assert draft_exp.status_code == 201, draft_exp.text
    assert draft_exp.json()["mode"] == "draft"

    good_save = client.put(
        "/api/v1/projects/m5-api/manuscript/sections/results",
        json={
            "section_kind": "results",
            "title": "Experimental Results",
            "is_synthetic": True,
            "blocks": [
                {"block_id": "h1", "kind": "heading", "level": 1, "text": "Experimental Results"},
                {
                    "block_id": "p1",
                    "kind": "paragraph",
                    "runs": [
                        {"kind": "text", "text": "Synthetic calibration baseline measures "},
                        {"kind": "result", "result_id": result_id, "format": "decimal_2"},
                        {"kind": "text", "text": " consistent with "},
                        {"kind": "citation", "evidence_ids": [ev_id]},
                        {"kind": "text", "text": "."},
                    ],
                },
                {
                    "block_id": "f1",
                    "kind": "figure_ref",
                    "artifact_id": png_id,
                    "label": "Figure 1",
                    "caption": "Synthetic calibration baseline plot.",
                    "is_synthetic": True,
                },
                {
                    "block_id": "lim1",
                    "kind": "limitation",
                    "text": "Results reflect synthetic calibration fixtures and require physical cohort replication.",
                },
            ],
            "expected_revision_id": rev1,
            "check_concurrency": True,
        },
        headers=hdrs,
    )
    assert good_save.status_code == 200, good_save.text

    meth_save = client.put(
        "/api/v1/projects/m5-api/manuscript/sections/methodology",
        json={
            "section_kind": "methodology",
            "title": "Methodology",
            "is_synthetic": True,
            "blocks": [
                {"block_id": "m-h1", "kind": "heading", "level": 1, "text": "Deterministic Analysis"},
                {
                    "block_id": "m-p1",
                    "kind": "paragraph",
                    "runs": [{"kind": "text", "text": "All metrics are computed via registered descriptive_stats_v1."}],
                },
            ],
            "expected_revision_id": None,
            "check_concurrency": True,
        },
        headers=hdrs,
    )
    assert meth_save.status_code == 200

    rev_clean = client.post("/api/v1/projects/m5-api/review/run", headers=hdrs)
    assert rev_clean.status_code == 200
    assert rev_clean.json()["open_blocking_count"] == 0
    assert rev_clean.json()["ready_for_final_approval"] is True
    m_hash = rev_clean.json()["manuscript_hash"]

    bad_app = client.post(
        "/api/v1/projects/m5-api/review/final-approval",
        json={"decision": "approved", "expected_manuscript_hash": "0" * 64},
        headers=hdrs,
    )
    assert bad_app.status_code == 409

    good_app = client.post(
        "/api/v1/projects/m5-api/review/final-approval",
        json={"decision": "approved", "expected_manuscript_hash": m_hash, "note": "Tribunal approved"},
        headers=hdrs,
    )
    assert good_app.status_code == 200
    assert good_app.json()["status"] == "approved"

    ver_exp = client.post(
        "/api/v1/projects/m5-api/export",
        json={"title": "Verified M5 Study", "mode": "verified", "compile_pdf": True},
        headers=hdrs,
    )
    assert ver_exp.status_code == 201, ver_exp.text
    exp_body = ver_exp.json()
    assert exp_body["mode"] == "verified"
    assert exp_body["is_synthetic"] is True
    assert "manuscript.md" in exp_body["files"]
    assert "paper.tex" in exp_body["files"]
    assert "references.bib" in exp_body["files"]
    assert "reports/review_report.json" in exp_body["files"]
    assert "reproducibility/manifest.json" in exp_body["files"]
    assert any(f.startswith("figures/") and f.endswith(".png") for f in exp_body["files"])
    assert not any(f.endswith("sample_paper.pdf") for f in exp_body["files"])

    dl = client.get(
        f"/api/v1/projects/m5-api/export/bundle/{exp_body['bundle_artifact_id']}",
        headers={"Host": "127.0.0.1:8765"},
    )
    assert dl.status_code == 200
    with zipfile.ZipFile(io.BytesIO(dl.content), "r") as zf:
        names = set(zf.namelist())
        assert "paper.tex" in names
        assert "references.bib" in names
        manifest = json.loads(zf.read("reproducibility/manifest.json").decode("utf-8"))
        assert manifest["manuscript_hash"] == m_hash
        assert manifest["external_pdf_redistribution"] == "excluded_by_policy"

    runner = CliRunner()
    v_cli = runner.invoke(cli_app, ["verify", "m5-api", "--json"])
    assert v_cli.exit_code == 0, v_cli.stdout
    e_cli = runner.invoke(cli_app, ["export", "m5-api", "--mode", "draft", "--no-pdf", "--json"])
    assert e_cli.exit_code == 0, e_cli.stdout
