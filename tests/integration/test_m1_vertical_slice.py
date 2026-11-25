"""Integration tests for M1 vertical slice: worker, LangGraph checkpoints, holds, SSE, and API."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aether.api.app import create_app
from aether.config import Settings
from aether.domain.errors import ConflictError
from aether.storage.db import db_session
from aether.worker import WorkerRunner


def _auth_client(tmp_path: Path) -> tuple[TestClient, Settings]:
    settings = Settings(data_root=tmp_path / "projects", _env_file=None)
    app = create_app(settings, bootstrap_token="boot-m1-secret", repo_root=Path.cwd())  # noqa: S106
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    pre_sess = client.get("/api/v1/auth/session")
    assert pre_sess.status_code == 200 and pre_sess.json()["authenticated"] is False
    boot = client.post("/api/v1/auth/bootstrap", headers={"X-AETHER-Bootstrap": "boot-m1-secret"})
    assert boot.status_code == 200
    csrf = boot.json()["csrf_token"]
    client.headers.update({"Origin": "http://127.0.0.1:8765", "X-CSRF-Token": csrf})
    # TestClient session refresh returns authenticated=True and fresh CSRF cleanly
    sess = client.get("/api/v1/auth/session")
    assert sess.status_code == 200
    assert sess.json()["authenticated"] is True
    client.headers.update({"X-CSRF-Token": sess.json()["csrf_token"]})
    return client, settings


def test_m1_end_to_end_sample_vertical_slice_approval_and_sse(tmp_path: Path) -> None:
    client, settings = _auth_client(tmp_path)

    # 1. Create isolated project + populate explicit sample fixture
    created = client.post(
        "/api/v1/projects",
        json={
            "slug": "wifi-csi-m1",
            "display_name": "Wi-Fi CSI Vertical Slice",
            "objective": "Verify presence sensing vertical slice on synthetic fixture.",
        },
    )
    assert created.status_code == 201
    project_id = created.json()["project_id"]

    sample_res = client.post(f"/api/v1/projects/{project_id}/sample")
    assert sample_res.status_code == 201
    assert "Sample workspace" in sample_res.json()["label"]

    # 2. Enqueue run idempotently
    run_res = client.post(
        f"/api/v1/projects/{project_id}/runs",
        json={"idempotency_key": "m1-run-1"},
    )
    assert run_res.status_code == 202
    run_id = run_res.json()["run_id"]
    run_dup = client.post(
        f"/api/v1/projects/{project_id}/runs",
        json={"idempotency_key": "m1-run-1"},
    )
    assert run_dup.status_code == 202
    assert run_dup.json()["run_id"] == run_id

    # 3. Execute worker once -> reaches waiting_approval durably
    worker = WorkerRunner(settings, repo_root=Path.cwd())
    outcome1 = worker.run_once()
    assert outcome1 is not None
    assert outcome1["run_status"] == "waiting_approval"
    assert outcome1["interrupted"] is True

    detail = client.get(f"/api/v1/projects/{project_id}/runs/{run_id}").json()
    assert detail["run"]["status"] == "waiting_approval"
    assert detail["evidence_count"] >= 2
    assert detail["experiment_result_count"] == 5
    assert detail["section_count"] == 1
    assert len(detail["approvals"]) == 1
    approval = detail["approvals"][0]
    assert approval["status"] == "pending"

    # Verify evidence includes both supports and contradicts records
    ev_items = client.get(f"/api/v1/projects/{project_id}/evidence").json()["items"]
    relations = {item["relation"] for item in ev_items}
    assert "supports" in relations
    assert "contradicts" in relations

    # Verify section contains synthetic notice, citation key, and rendered numeric metrics
    sections = client.get(f"/api/v1/projects/{project_id}/sections").json()["items"]
    assert len(sections) == 1
    assert "83.3%" in sections[0]["markdown"]
    assert "Sample workspace · synthetic research" in sections[0]["markdown"]

    # 4. Stale target_hash rejection -> HTTP 409 with current_target_hash
    stale = client.post(
        f"/api/v1/projects/{project_id}/runs/{run_id}/approvals",
        json={
            "approval_id": approval["approval_id"],
            "decision": "approved",
            "expected_target_hash": "0" * 64,
        },
    )
    assert stale.status_code == 409
    assert stale.json()["code"] == "stale_approval"
    assert stale.json()["field_errors"]["current_target_hash"] == approval["target_hash"]

    # 5. Approve exact target hash -> worker resumes LangGraph interrupt -> completed_verified
    approved = client.post(
        f"/api/v1/projects/{project_id}/runs/{run_id}/approvals",
        json={
            "approval_id": approval["approval_id"],
            "decision": "approved",
            "expected_target_hash": approval["target_hash"],
            "note": "Verified synthetic slice spans and metrics.",
        },
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    outcome2 = worker.run_once()
    assert outcome2 is not None
    assert outcome2["run_status"] == "completed_verified"
    assert outcome2["interrupted"] is False

    # 6. Resuming completed run must fail 409
    bad_resume = client.post(f"/api/v1/projects/{project_id}/runs/{run_id}/resume")
    assert bad_resume.status_code == 409

    # 7. SSE replay yields monotonic sequence IDs and run.completed
    sse_res = client.get(f"/api/v1/projects/{project_id}/runs/{run_id}/events?once=true")
    assert sse_res.status_code == 200
    assert "event: update" in sse_res.text
    seqs = [int(ln.split(":", 1)[1]) for ln in sse_res.text.splitlines() if ln.startswith("id: ")]
    assert seqs == sorted(seqs) and len(seqs) >= 8
    assert "run.completed" in sse_res.text


def test_m1_quota_hold_resume_and_fingerprint_reuse(tmp_path: Path) -> None:
    client, settings = _auth_client(tmp_path)
    proj = client.post(
        "/api/v1/projects",
        json={
            "slug": "quota-resume-proj",
            "display_name": "Quota Resume",
            "objective": "Test durable quota hold and upstream stage reuse.",
        },
    ).json()
    pid = proj["project_id"]
    client.post(f"/api/v1/projects/{pid}/sample")

    run = client.post(
        f"/api/v1/projects/{pid}/runs",
        json={"simulate_quota_hold": True},
    ).json()
    rid = run["run_id"]

    worker = WorkerRunner(settings, repo_root=Path.cwd())
    out1 = worker.run_once()
    assert out1 is not None and out1["run_status"] == "waiting_quota"

    detail1 = client.get(f"/api/v1/projects/{pid}/runs/{rid}").json()
    stg10_attempts = [a for a in detail1["stage_attempts"] if a["stage_id"] == "STG-10"]
    assert stg10_attempts[-1]["ui_status"] == "waiting_quota"
    assert detail1["experiment_result_count"] == 5

    # Resume -> should NOT re-run STG-12 (experiment rows remain exactly 5, not 10)
    resumed = client.post(f"/api/v1/projects/{pid}/runs/{rid}/resume")
    assert resumed.status_code == 202

    out2 = worker.run_once()
    assert out2 is not None and out2["run_status"] == "waiting_approval"

    detail2 = client.get(f"/api/v1/projects/{pid}/runs/{rid}").json()
    assert detail2["experiment_result_count"] == 5
    stg12_attempts = [a for a in detail2["stage_attempts"] if a["stage_id"] == "STG-12"]
    assert len(stg12_attempts) == 1

    # Simulate lost checkpoints.sqlite before next invocation -> DB input_fingerprint reuses all prior stages cleanly
    proj_row = worker.catalog.get_project(pid)
    cp_db = Path(proj_row["root"]) / "database" / "checkpoints.sqlite"
    cp_db.unlink(missing_ok=True)
    from aether.workflow.vertical_slice import execute_vertical_slice

    replayed = execute_vertical_slice(
        project_root=Path(proj_row["root"]),
        project_id=pid,
        run_id=rid,
        settings=settings,
        skills_root=Path.cwd() / "skills",
    )
    assert "__interrupt__" in replayed
    detail3 = client.get(f"/api/v1/projects/{pid}/runs/{rid}").json()
    reused_events = [e for e in detail3["recent_events"] if e["type"] == "stage.progress" and e["payload"].get("reused")]
    assert len(reused_events) >= 7
    assert detail3["experiment_result_count"] == 5


def test_m1_stale_lease_recovery_lock_exclusion_and_upload_security(tmp_path: Path) -> None:
    client, settings = _auth_client(tmp_path)
    proj = client.post(
        "/api/v1/projects",
        json={
            "slug": "upload-recover",
            "display_name": "Upload & Recovery",
            "objective": "Verify upload sanitization, lock exclusivity, and expired lease recovery.",
        },
    ).json()
    pid = proj["project_id"]

    # Negative upload checks: bad extension / traversal name / invalid PDF
    bad_ext = client.post(
        f"/api/v1/projects/{pid}/inputs",
        data={"kind": "source_pdf"},
        files={"file": ("evil.exe", io.BytesIO(b"MZ..."), "application/octet-stream")},
    )
    assert bad_ext.status_code == 422

    bad_pdf = client.post(
        f"/api/v1/projects/{pid}/inputs",
        data={"kind": "source_pdf"},
        files={"file": ("paper.pdf", io.BytesIO(b"not a pdf"), "application/pdf")},
    )
    assert bad_pdf.status_code == 422

    bad_csv_utf8 = client.post(
        f"/api/v1/projects/{pid}/inputs",
        data={"kind": "original_csv"},
        files={"file": ("binary.csv", io.BytesIO(b"\xff\xfe\xfd"), "text/csv")},
    )
    assert bad_csv_utf8.status_code == 422

    bad_ntfs_name = client.post(
        f"/api/v1/projects/{pid}/inputs",
        data={"kind": "original_csv"},
        files={"file": ("CON.csv", io.BytesIO(b"a,b\n1,2\n"), "text/csv")},
    )
    assert bad_ntfs_name.status_code == 422

    # Valid fixture setup + enqueue
    client.post(f"/api/v1/projects/{pid}/sample")
    run = client.post(f"/api/v1/projects/{pid}/runs").json()
    rid = run["run_id"]

    # Simulate crashed dead worker holding expired lease in catalog.sqlite
    with db_session(settings.resolved_data_root(Path.cwd()) / "catalog.sqlite", immediate=True) as conn:
        conn.execute(
            """
            UPDATE jobs
            SET state = 'running', lease_owner = 'crashed-worker-99',
                lease_until = '2020-01-01T00:00:00Z', attempts = 1
            WHERE run_id = ?
            """,
            (rid,),
        )

    w1 = WorkerRunner(settings, repo_root=Path.cwd())
    w2 = WorkerRunner(settings, repo_root=Path.cwd())

    # Single-worker OS filelock must block concurrent owner while held
    from aether.storage.locks import acquire_process_lock

    with acquire_process_lock(w1.lock_path, timeout_seconds=0.0):
        with pytest.raises(ConflictError, match="Lock already held"):
            w2.run_once()

    # Once lock is free, w1 recovers the expired lease cleanly
    recovered = w1.run_once()
    assert recovered is not None
    assert recovered["run_status"] == "waiting_approval"

    # Pause & cancel validation check on a fresh run
    run2 = client.post(f"/api/v1/projects/{pid}/runs").json()
    cancelled = client.post(f"/api/v1/projects/{pid}/runs/{run2['run_id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    # Cancelled job must not be claimed by worker
    assert w1.run_once() is None
    _ = json.dumps(recovered)
