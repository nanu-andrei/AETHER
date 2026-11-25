"""M9 reliability, crash/lease recovery, port collision, spaces/Unicode paths, and security boundary tests."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from aether.api.app import create_app
from aether.config.settings import Settings
from aether.domain.errors import ConflictError, SecurityBoundaryError
from aether.services.doctor import run_doctor
from aether.services.projects import ProjectService
from aether.services.runs import RunService
from aether.storage.db import db_session
from aether.storage.locks import acquire_process_lock
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository
from aether.worker import WorkerRunner


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def test_m9_orphaned_worker_crash_recovery_and_checkpoint_resume(tmp_path: Path) -> None:
    """Kill/orphan recovery after worker OS lock re-acquisition resumes without duplicating stages."""
    data_root = tmp_path / "Dir With Spaces αβ" / "data"
    cfg = Settings(
        data_root=data_root,
        sample_mode_allowed=True,
        allow_external_llm=False,
        local_device="cpu",
        _env_file=None,
    )

    proj_svc = ProjectService(cfg, repo_root=_repo_root())
    created = proj_svc.create_project(
        slug="m9-crash-recovery",
        display_name="M9 Crash Recovery Study",
        objective="Verify crash/lease recovery and checkpoint continuity on spaces/Unicode root.",
    )
    proj_row = proj_svc.catalog.get_project(created.project_id)
    proj_root = Path(str(proj_row["root"]))

    run_svc = RunService(cfg, repo_root=_repo_root())
    run_svc.setup_sample_workspace(created.project_id)
    started = run_svc.enqueue_run(created.project_id)

    with db_session(run_svc.catalog.db_path) as conn:
        job_row = conn.execute(
            "SELECT job_id FROM jobs WHERE run_id = ? AND state IN ('queued', 'claimed')",
            (started.run_id,),
        ).fetchone()
        assert job_row is not None, "Expected a queued job for the new run"
        job_id = str(job_row["job_id"])

    # Simulate an earlier worker process dying mid-run with an active non-expired lease.
    w1 = WorkerRunner(cfg, repo_root=_repo_root(), worker_id="crashed-worker-1", lease_seconds=600)
    w1.catalog.ensure_ready()
    claimed = w1.catalog.claim_next_job(worker_id="crashed-worker-1", lease_seconds=600)
    assert claimed is not None and str(claimed["job_id"]) == job_id
    assert w1.catalog.mark_job_running(job_id=job_id, worker_id="crashed-worker-1", lease_seconds=600)

    # Lock contention check while another worker owns worker.lock
    w2 = WorkerRunner(cfg, repo_root=_repo_root(), worker_id="recovery-worker-2", heartbeat_interval=0.2)
    with acquire_process_lock(w1.lock_path, timeout_seconds=0.2):
        with pytest.raises(ConflictError) as lock_exc:
            w2.run_once()
        assert lock_exc.value.code == "lock_held"

    # Once w1's OS lock is gone, w2.run_forever() reclaims orphaned lease immediately and finishes to approval gate.
    stop_evt = threading.Event()

    def _stop_soon() -> None:
        deadline = time.monotonic() + 20.0
        repo = ProjectRepository(proj_root / "database" / "research.sqlite", project_id=created.project_id)
        while time.monotonic() < deadline:
            row = repo.get_run(started.run_id)
            if row["status"] == "waiting_approval":
                stop_evt.set()
                return
            time.sleep(0.15)
        stop_evt.set()

    watcher = threading.Thread(target=_stop_soon, daemon=True)
    watcher.start()
    w2.run_forever(stop_event=stop_evt, poll_interval=0.1)
    watcher.join(timeout=2.0)

    repo = ProjectRepository(proj_root / "database" / "research.sqlite", project_id=created.project_id)
    run_after = repo.get_run(started.run_id)
    assert run_after["status"] == "waiting_approval"

    with db_session(w2.catalog.db_path) as conn:
        job_row = conn.execute("SELECT state, attempts FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        assert job_row is not None
        assert job_row["state"] == "completed"
        assert int(job_row["attempts"]) >= 2

    stages = repo.list_stage_attempts(started.run_id)
    stage_ids = [str(s["stage_id"]) for s in stages]
    assert len(stage_ids) >= 7
    assert len(stage_ids) == len(set(stage_ids))


def _run_ps_logged(
    ps_exe: str,
    script: Path,
    extra_args: list[str],
    *,
    cwd: Path,
    log_stem: Path,
    timeout: int = 60,
) -> tuple[int, str, str]:
    """Run a PowerShell script redirecting stdout/stderr to files so background daemons cannot pin pipes."""
    out_path = log_stem.with_suffix(".out.log")
    err_path = log_stem.with_suffix(".err.log")
    with out_path.open("wb") as out_f, err_path.open("wb") as err_f:
        res = subprocess.run(  # noqa: S603
            [ps_exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *extra_args],
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            stdout=out_f,
            stderr=err_f,
            timeout=timeout,
            check=False,
        )
    return (
        res.returncode,
        out_path.read_text(encoding="utf-8", errors="replace"),
        err_path.read_text(encoding="utf-8", errors="replace"),
    )


def test_m9_start_ps1_handles_occupied_port_without_killing_unrelated_listener(tmp_path: Path) -> None:
    """Port collision probes free loopback port cleanly without killing unrelated process, and idempotent attach works."""
    repo_root = _repo_root()
    if not (repo_root / "web" / "out" / "index.html").is_file():
        pytest.skip("Static web/out bundle missing")

    ps_exe = shutil.which("powershell")
    if ps_exe is None:
        pytest.skip("powershell executable not found on PATH")

    # Ensure no leftover workspace runtime processes clash before testing explicit occupied port
    stop_rc, stop_out, stop_err = _run_ps_logged(
        ps_exe,
        repo_root / "scripts" / "stop.ps1",
        [],
        cwd=repo_root,
        log_stem=tmp_path / "pre_stop",
    )
    assert stop_rc == 0, f"pre-stop failed: {stop_out}\n{stop_err}"

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    occupied_port = int(sock.getsockname()[1])
    sock.listen(1)

    try:
        # StrictPort must refuse rather than substituting or killing unrelated listener
        strict_rc, _strict_out, _strict_err = _run_ps_logged(
            ps_exe,
            repo_root / "scripts" / "start.ps1",
            ["-Port", str(occupied_port), "-NoBrowser", "-NoWorker", "-StrictPort"],
            cwd=repo_root,
            log_stem=tmp_path / "strict_start",
            timeout=30,
        )
        assert strict_rc != 0

        # Non-strict mode probes next free loopback port cleanly
        start_rc, start_out, start_err = _run_ps_logged(
            ps_exe,
            repo_root / "scripts" / "start.ps1",
            ["-Port", str(occupied_port), "-NoBrowser", "-NoWorker"],
            cwd=repo_root,
            log_stem=tmp_path / "free_start",
            timeout=60,
        )
        assert start_rc == 0, f"start.ps1 failed: {start_out}\n{start_err}"
        assert "occupied by another process" in start_out

        pid_meta = json.loads((repo_root / "projects" / ".runtime" / "api.pid.json").read_text(encoding="utf-8"))
        chosen_port = int(pid_meta["port"])
        assert chosen_port > occupied_port

        # Repeated launch attaches idempotently to the healthy running instance
        relaunch_rc, relaunch_out, relaunch_err = _run_ps_logged(
            ps_exe,
            repo_root / "scripts" / "start.ps1",
            ["-Port", str(occupied_port), "-NoBrowser", "-NoWorker"],
            cwd=repo_root,
            log_stem=tmp_path / "relaunch",
            timeout=30,
        )
        assert relaunch_rc == 0, f"relaunch failed: {relaunch_out}\n{relaunch_err}"
        assert "AETHER already running" in relaunch_out

        # Unrelated dummy socket must remain bound and intact
        assert sock.getsockname()[1] == occupied_port
    finally:
        sock.close()
        _run_ps_logged(
            ps_exe,
            repo_root / "scripts" / "stop.ps1",
            [],
            cwd=repo_root,
            log_stem=tmp_path / "post_stop",
        )


def test_m9_security_boundaries_and_secret_redaction(tmp_path: Path) -> None:
    """Host/Origin/CSRF/CSP/secret/symlink/offline-CPU boundaries enforce deny-by-default rules."""
    data_root = tmp_path / "sec_data"
    cfg = Settings(
        data_root=data_root,
        gemini_api_key=SecretStr("AIzaSyDummySecretValueNeverLeak999"),
        openalex_api_key=SecretStr("oa_secret_never_leak"),
        semantic_scholar_api_key=SecretStr("s2_secret_never_leak"),
        port=8765,
        local_device="cpu",
        allow_external_llm=False,
        _env_file=None,
    )
    boot_secret = secrets.token_urlsafe(16)
    app = create_app(cfg, bootstrap_token=boot_secret, repo_root=_repo_root())
    client = TestClient(app, base_url="http://127.0.0.1:8765")

    # 1. Host allowlist blocks DNS rebinding Host
    bad_host = client.get("/api/v1/health", headers={"Host": "evil.example.com:8765"})
    assert bad_host.status_code == 403
    assert bad_host.json()["code"] == "disallowed_host"

    # 2. Security headers present on responses (CSP, X-Content-Type-Options, X-Frame-Options)
    health_res = client.get("/api/v1/health")
    assert health_res.status_code == 200
    assert health_res.headers.get("x-content-type-options") == "nosniff"
    assert health_res.headers.get("x-frame-options") == "DENY"
    assert "default-src 'self'" in (health_res.headers.get("content-security-policy") or "")

    # 3. Unauthenticated /capabilities returns 401/403 (requires session)
    unauth_caps = client.get("/api/v1/capabilities")
    assert unauth_caps.status_code == 403

    # 4. Origin check blocks cross-origin mutations
    bad_origin = client.post(
        "/api/v1/auth/bootstrap",
        headers={"Origin": "https://evil.example.com"},
        json={"bootstrap_token": boot_secret},
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["code"] == "disallowed_origin"

    # 5. Valid bootstrap -> session cookie + CSRF required for mutations
    ok_boot = client.post(
        "/api/v1/auth/bootstrap",
        headers={"Origin": "http://127.0.0.1:8765"},
        json={"bootstrap_token": boot_secret},
    )
    assert ok_boot.status_code == 200
    csrf_token = ok_boot.json()["csrf_token"]

    no_csrf = client.post(
        "/api/v1/projects",
        headers={"Origin": "http://127.0.0.1:8765"},
        json={"slug": "no-csrf-proj", "display_name": "No CSRF", "objective": "Should be blocked cleanly."},
    )
    assert no_csrf.status_code == 403

    # 6. Authenticated capabilities never disclose raw API secrets and report truthful local readiness
    caps_res = client.get("/api/v1/capabilities")
    assert caps_res.status_code == 200
    combined = health_res.text + caps_res.text
    assert "AIzaSyDummySecretValueNeverLeak999" not in combined
    assert "oa_secret_never_leak" not in combined
    assert "s2_secret_never_leak" not in combined

    # 7. Valid CSRF enables validation checks; reserved Windows slugs remain rejected cleanly
    bad_slug = client.post(
        "/api/v1/projects",
        headers={"Origin": "http://127.0.0.1:8765", "X-CSRF-Token": csrf_token},
        json={"slug": "con", "display_name": "Reserved", "objective": "Blocked Windows reserved slug."},
    )
    assert bad_slug.status_code == 422

    # 8. Path traversal / null byte rejection at storage boundary
    with pytest.raises(SecurityBoundaryError):
        safe_resolve_under(tmp_path, "../escape.txt")
    with pytest.raises(SecurityBoundaryError):
        safe_resolve_under(tmp_path, "sub\x00evil.txt")

    # 9. Doctor reports local_ready=True cleanly with empty PATH and unconfigured secrets redacted
    doctor_offline = run_doctor(cfg, repo_root=_repo_root(), live=False)
    assert doctor_offline.local_ready is True
    assert doctor_offline.allow_external_llm is False

    clean_env = dict(os.environ)
    clean_env["PATH"] = str(Path(sys.executable).parent)
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "aether.cli", "doctor", "--json"],
        cwd=str(_repo_root()),
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    doc = json.loads(proc.stdout)
    assert doc["local_ready"] is True
    assert "AIzaSyDummySecretValueNeverLeak999" not in proc.stdout

    # 10. Launch-AETHER.cmd does not pass -ExecutionPolicy Bypass
    cmd_text = (_repo_root() / "Launch-AETHER.cmd").read_text(encoding="utf-8")
    assert "-ExecutionPolicy Bypass" not in cmd_text


def test_m9_defense_in_depth_hardening_guards(tmp_path: Path) -> None:
    """Verify M9 Low defense-in-depth fixes: live peer metadata, restricted bootstrap file, cache containment, originality recheck."""
    import httpx
    import typer

    from aether.academic.download import _validate_connected_peer
    from aether.cli import _write_restricted_bootstrap_token
    from aether.domain.errors import ValidationError
    from aether.domain.ids import new_uuid, utc_now_iso
    from aether.domain.statuses import ApprovalKind
    from aether.manuscript.authoring import save_section_document
    from aether.manuscript.export import export_manuscript_bundle
    from aether.manuscript.schema import Heading, Paragraph, SectionDocument, TextRun

    # 1. Fail-closed peer metadata when allow_missing_stream=False
    fake_resp = httpx.Response(200, request=httpx.Request("GET", "https://example.org/paper.pdf"))
    with pytest.raises(SecurityBoundaryError):
        _validate_connected_peer(fake_resp, allow_missing_stream=False)
    _validate_connected_peer(fake_resp, allow_missing_stream=True)

    # 2. Restricted bootstrap file writes clean token and rejects symlinks when OS allows symlink creation
    boot_path = tmp_path / "runtime" / "bootstrap.token"
    _write_restricted_bootstrap_token(boot_path, "secret-token-value")
    assert boot_path.read_text(encoding="utf-8") == "secret-token-value"
    symlink_target = tmp_path / "runtime" / "sym.token"
    try:
        symlink_target.symlink_to(boot_path)
    except OSError:
        pass
    else:
        with pytest.raises(typer.BadParameter):
            _write_restricted_bootstrap_token(symlink_target, "should-fail")

    # 3. get_provider_cache resolves relative_path safely under project root
    cfg = Settings(data_root=tmp_path / "data", _env_file=None)
    proj_svc = ProjectService(cfg, repo_root=_repo_root())
    proj = proj_svc.create_project(
        slug="m9-hardening-proj",
        display_name="M9 Hardening Project",
        objective="Verify defense-in-depth originality carry-forward and provider cache path containment.",
    )
    proj_root = Path(str(proj_svc.catalog.get_project(proj.project_id)["root"]))
    repo = ProjectRepository(proj_root / "database" / "research.sqlite", project_id=proj.project_id)
    with db_session(repo.db_path, immediate=True) as conn:
        bad_art_id = new_uuid()
        conn.execute(
            """
            INSERT INTO artifacts(
                artifact_id, kind, relative_path, sha256, bytes, schema_version, producer_stage, created_at, valid
            )
            VALUES (?, 'provider_cache', '../escape.json', ?, 10, 1, 'STG-02', ?, 1)
            """,
            (bad_art_id, "0" * 64, utc_now_iso()),
        )
        conn.execute(
            """
            INSERT INTO provider_cache(cache_key, provider, expires_at, artifact_id, metadata_json)
            VALUES ('bad-key', 'openalex', NULL, ?, '{}')
            """,
            (bad_art_id,),
        )
    with pytest.raises(SecurityBoundaryError):
        repo.get_provider_cache(cache_key="bad-key")

    # 4. Prior flagged originality check blocks verified export across subsequent section edit until re-checked
    sec_v1 = SectionDocument(
        section_id="introduction",
        section_kind="introduction",
        title="Introduction",
        is_synthetic=True,
        blocks=[Heading(block_id="h1", level=1, text="Introduction"), Paragraph(block_id="p1", runs=[TextRun(text="Initial text.")])],
    )
    save_section_document(project_root=proj_root, repo=repo, doc=sec_v1, check_concurrency=False)
    hash_v1 = repo.compute_current_manuscript_hash()
    run_id = repo.ensure_manuscript_run()
    first_rev_id = str(repo.list_sections()[0]["current_revision_id"])
    with db_session(repo.db_path, immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO originality_checks(
                check_id, run_id, section_revision_id, manuscript_hash,
                checked_corpus_hash, report_artifact_id, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, 'flagged_needs_review', ?)
            """,
            (new_uuid(), run_id, first_rev_id, hash_v1, "0" * 64, bad_art_id, utc_now_iso()),
        )

    sec_v2 = SectionDocument(
        section_id="introduction",
        section_kind="introduction",
        title="Introduction",
        is_synthetic=True,
        blocks=[Heading(block_id="h1", level=1, text="Introduction"), Paragraph(block_id="p1", runs=[TextRun(text="Edited text without re-checking originality.")])],
    )
    save_section_document(project_root=proj_root, repo=repo, doc=sec_v2, check_concurrency=False)
    hash_v2 = repo.compute_current_manuscript_hash()
    pending_fm = repo.create_or_get_pending_approval(run_id=run_id, kind=ApprovalKind.FINAL_MANUSCRIPT, target_hash=hash_v2)
    repo.decide_approval(run_id=run_id, approval_id=pending_fm.approval_id, decision="approved", expected_target_hash=hash_v2)
    with pytest.raises(ValidationError) as exc_info:
        export_manuscript_bundle(project_root=proj_root, repo=repo, title="Recheck Required", mode="verified", compile_pdf=False)
    assert exc_info.value.code == "originality_recheck_required"
