"""Integration and loopback security tests for FastAPI v1 baseline and doctor."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from aether.api.app import create_app
from aether.config import Settings
from aether.services.doctor import run_doctor


def _make_client(tmp_path: Path, bootstrap_token: str = "boot-secret-123") -> TestClient:  # noqa: S107
    settings = Settings(data_root=tmp_path / "projects", _env_file=None)
    app = create_app(settings, bootstrap_token=bootstrap_token, repo_root=tmp_path)
    return TestClient(app, base_url="http://127.0.0.1:8765")


def test_health_auth_bootstrap_projects_and_security_boundaries(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    # Unauthenticated health works offline with zero network
    h = client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"
    assert h.json()["db_status"] == "ok"

    # Protected routes require session cookie
    unauth = client.get("/api/v1/capabilities")
    assert unauth.status_code == 403
    assert unauth.headers["content-type"].startswith("application/problem+json")

    # Host header outside loopback or wrong port rejected and still gets security headers
    bad_host = client.get("/api/v1/health", headers={"Host": "evil.example:8765"})
    assert bad_host.status_code == 403
    assert bad_host.headers.get("X-Content-Type-Options") == "nosniff"
    assert "'unsafe-inline'" not in bad_host.headers.get("Content-Security-Policy", "").split("script-src", 1)[1].split(";", 1)[0]

    wrong_port_host = client.get("/api/v1/health", headers={"Host": "127.0.0.1:9999"})
    assert wrong_port_host.status_code == 403

    from aether.api.auth import is_allowed_host

    assert is_allowed_host("127.0.0.1:\u00b2", port=8765) is False

    # Untrusted X-Request-ID is replaced instead of echoed
    clean_req = client.get("/api/v1/health", headers={"X-Request-ID": "bad\r\nid spaces"})
    assert clean_req.status_code == 200
    assert clean_req.headers["X-Request-ID"] != "bad\r\nid spaces"

    # Invalid bootstrap token rejected
    bad_boot = client.post("/api/v1/auth/bootstrap", headers={"X-AETHER-Bootstrap": "wrong"})
    assert bad_boot.status_code == 403

    # Valid bootstrap sets HttpOnly cookie and returns CSRF token
    boot = client.post("/api/v1/auth/bootstrap", headers={"X-AETHER-Bootstrap": "boot-secret-123"})
    assert boot.status_code == 200
    csrf_token = boot.json()["csrf_token"]
    assert "aether_session=" in boot.headers.get("set-cookie", "")
    assert "httponly" in boot.headers.get("set-cookie", "").lower()

    # Capabilities endpoint works with session cookie and hides secrets
    caps = client.get("/api/v1/capabilities")
    assert caps.status_code == 200
    assert caps.json()["local_ready"] is True
    assert caps.json()["provider_config_state"] == "unconfigured"

    # Mutation without CSRF rejected
    no_csrf = client.post(
        "/api/v1/projects",
        json={"slug": "wifi-csi", "display_name": "CSI", "objective": "Test objective"},
        headers={"Origin": "http://127.0.0.1:8765"},
    )
    assert no_csrf.status_code == 403

    # Mutation with foreign or wrong-port Origin rejected (with security headers)
    for bad_org in ("https://attacker.example", "http://127.0.0.1:9999", "http://127.0.0.1:"):
        bad_origin = client.post(
            "/api/v1/projects",
            json={"slug": "wifi-csi", "display_name": "CSI", "objective": "Test objective"},
            headers={"Origin": bad_org, "X-CSRF-Token": csrf_token},
        )
        assert bad_origin.status_code == 403
        assert bad_origin.headers.get("X-Frame-Options") == "DENY"

    # Selected paper validation rejects empty objects and non-http schemes
    bad_paper = client.post(
        "/api/v1/projects",
        json={
            "slug": "wifi-csi",
            "display_name": "Wi-Fi CSI",
            "objective": "Investigate human presence detection.",
            "selected_papers": [{"url": "file:///C:/secret.pdf"}],
        },
        headers={"Origin": "http://127.0.0.1:8765", "X-CSRF-Token": csrf_token},
    )
    assert bad_paper.status_code == 422

    # Valid project creation succeeds
    created = client.post(
        "/api/v1/projects",
        json={"slug": "wifi-csi", "display_name": "Wi-Fi CSI", "objective": "Investigate human presence detection."},
        headers={"Origin": "http://127.0.0.1:8765", "X-CSRF-Token": csrf_token},
    )
    assert created.status_code == 201
    assert created.json()["slug"] == "wifi-csi"

    # Duplicate slug returns 409 Conflict ProblemDetails
    dup = client.post(
        "/api/v1/projects",
        json={"slug": "wifi-csi", "display_name": "Dup", "objective": "Investigate human presence detection."},
        headers={"Origin": "http://127.0.0.1:8765", "X-CSRF-Token": csrf_token},
    )
    assert dup.status_code == 409
    assert dup.headers["content-type"].startswith("application/problem+json")

    # Unknown /api route returns JSON ProblemDetails 404
    missing_api = client.get("/api/v1/nonexistent")
    assert missing_api.status_code == 404
    assert missing_api.headers["content-type"].startswith("application/problem+json")


def test_doctor_offline_truthful_without_api_key(tmp_path: Path) -> None:
    settings = Settings(data_root=tmp_path / "projects", _env_file=None)
    caps = run_doctor(settings, repo_root=tmp_path, live=False)
    assert caps.local_ready is True
    assert caps.research_run_eligible is False
    assert caps.gemini_key_present is False


def test_static_js_serves_javascript_mime_under_nosniff(tmp_path: Path) -> None:
    out_dir = tmp_path / "web" / "out"
    (out_dir / "workspace" / "__next.workspace").mkdir(parents=True)
    (out_dir / "index.html").write_text("<html><script>console.log(1)</script></html>", encoding="utf-8")
    (out_dir / "404.html").write_text("<html>not found</html>", encoding="utf-8")
    (out_dir / "bundle.js").write_text("console.log('ok');", encoding="utf-8")
    (out_dir / "workspace" / "__next.workspace" / "__PAGE__.txt").write_text("0:ok", encoding="utf-8")
    settings = Settings(data_root=tmp_path / "projects", _env_file=None)
    app = create_app(settings, bootstrap_token="boot-secret", repo_root=tmp_path)  # noqa: S106
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    res = client.get("/bundle.js")
    assert res.status_code == 200
    assert "javascript" in res.headers["content-type"].lower()
    assert res.headers["x-content-type-options"] == "nosniff"

    rsc_res = client.get("/workspace/__next.workspace.__PAGE__.txt")
    assert rsc_res.status_code == 200
    assert rsc_res.text == "0:ok"


def test_non_default_port_allows_bootstrap_and_csrf_mutations(tmp_path: Path) -> None:
    settings = Settings(data_root=tmp_path / "projects", port=9012, _env_file=None)
    app = create_app(settings, bootstrap_token="boot-9012", repo_root=tmp_path)  # noqa: S106
    client = TestClient(app, base_url="http://127.0.0.1:9012")
    boot = client.post("/api/v1/auth/bootstrap", headers={"X-AETHER-Bootstrap": "boot-9012"})
    assert boot.status_code == 200
    csrf_token = boot.json()["csrf_token"]
    created = client.post(
        "/api/v1/projects",
        json={"slug": "custom-port-proj", "display_name": "Port 9012", "objective": "Test custom bound port CSRF"},
        headers={"Origin": "http://127.0.0.1:9012", "X-CSRF-Token": csrf_token},
    )
    assert created.status_code == 201
    assert created.json()["slug"] == "custom-port-proj"
