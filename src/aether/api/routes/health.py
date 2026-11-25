"""Health, auth bootstrap, and capability diagnostic endpoints."""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response

from aether import __api_contract_version__, __version__
from aether.api.auth import SESSION_COOKIE_NAME, issue_session, require_session
from aether.domain.ids import utc_now
from aether.domain.schemas import (
    BootstrapRequest,
    BootstrapResponse,
    CapabilitiesResponse,
    HealthResponse,
    SessionStatusResponse,
)
from aether.services.doctor import run_doctor
from aether.storage.db import db_session
from aether.storage.repositories import CatalogRepository

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health(request: Request, response: Response) -> HealthResponse:
    """Zero-network minimal liveness and readiness probe."""
    catalog = request.app.state.catalog
    repo_root = request.app.state.repo_root
    db_ok = True
    instance_id = "unknown"
    worker_status = "offline"
    heartbeat_age: float | None = None

    try:
        with db_session(catalog.db_path) as conn:
            conn.execute("SELECT 1").fetchone()
        instance_id = catalog.get_or_create_instance_id()
        hb = catalog.get_worker_heartbeat()
        if hb and hb.get("heartbeat_at"):
            hb_dt = datetime.fromisoformat(str(hb["heartbeat_at"]).replace("Z", "+00:00"))
            heartbeat_age = max(0.0, (utc_now() - hb_dt).total_seconds())
            worker_status = "online" if heartbeat_age <= 30.0 else "stale"
    except Exception:
        db_ok = False
        response.status_code = 503

    out_dir = repo_root / "web" / "out"
    static_ready = (out_dir / "index.html").is_file()
    build_id_path = repo_root / "web" / ".next" / "BUILD_ID"
    frontend_build_id = (
        build_id_path.read_text(encoding="utf-8").strip()
        if build_id_path.is_file()
        else ("exported" if static_ready else None)
    )

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        instance_id=instance_id,
        release_version=__version__,
        api_contract_version=__api_contract_version__,
        db_status="ok" if db_ok else "error",
        worker_status=worker_status,  # type: ignore[arg-type]
        worker_heartbeat_age_seconds=heartbeat_age,
        static_ui_ready=static_ready,
        frontend_build_id=frontend_build_id,
    )


@router.post("/auth/bootstrap", response_model=BootstrapResponse)
def bootstrap_auth(
    request: Request,
    response: Response,
    body: BootstrapRequest | None = None,
    x_aether_bootstrap: Annotated[str | None, Header(alias="X-AETHER-Bootstrap")] = None,
) -> BootstrapResponse:
    """Exchange server startup bootstrap token for HttpOnly session cookie + CSRF token."""
    provided = x_aether_bootstrap or (body.bootstrap_token if body is not None else None)
    issued = issue_session(
        catalog=request.app.state.catalog,
        provided_token=provided,
        expected_bootstrap_token=request.app.state.bootstrap_token,
        response=response,
    )
    return BootstrapResponse(
        csrf_token=issued["csrf_token"],
        expires_at=datetime.fromisoformat(issued["expires_at"].replace("Z", "+00:00")),
    )


@router.get("/auth/session", response_model=SessionStatusResponse)
def current_session(request: Request) -> SessionStatusResponse:
    """Inspect current loopback cookie cleanly (without 403 browser noise) and rotate CSRF if authenticated."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return SessionStatusResponse(authenticated=False)
    catalog: CatalogRepository = request.app.state.catalog
    session = catalog.validate_session(token)
    if session is None:
        return SessionStatusResponse(authenticated=False)
    new_csrf = secrets.token_urlsafe(24)
    rotated = catalog.rotate_session_csrf(
        session_id=str(session["session_id"]),
        new_csrf_token=new_csrf,
    )
    return SessionStatusResponse(
        authenticated=True,
        csrf_token=new_csrf,
        expires_at=datetime.fromisoformat(rotated["expires_at"].replace("Z", "+00:00")),
    )


@router.get("/capabilities", response_model=CapabilitiesResponse)
def capabilities(
    request: Request,
    _session: Annotated[dict[str, str], Depends(require_session)],
) -> CapabilitiesResponse:
    """Return local capability readiness and non-secret Gemini config state."""
    return run_doctor(
        request.app.state.settings,
        repo_root=request.app.state.repo_root,
        live=False,
        catalog_repo=request.app.state.catalog,
    )
