"""Loopback session, bootstrap handshake, Host allowlist, Origin, and CSRF enforcement."""

from __future__ import annotations

import hmac
import secrets
from typing import Annotated

from fastapi import Depends, Header, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp

from aether.domain.errors import SecurityBoundaryError
from aether.domain.ids import sha256_bytes
from aether.storage.repositories import CatalogRepository

SESSION_COOKIE_NAME = "aether_session"
MUTATING_METHODS: frozenset[str] = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def is_allowed_host(host_header: str | None, *, port: int) -> bool:
    if not host_header:
        return False
    cleaned = host_header.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned) or "/" in cleaned or "@" in cleaned:
        return False
    if cleaned.count(":") > 1:
        return False
    host_only, sep, raw_port = cleaned.partition(":")
    if host_only.lower() not in {"127.0.0.1", "localhost"}:
        return False
    if sep == ":":
        return raw_port.isascii() and raw_port.isdigit() and int(raw_port) == port
    return port == 80


def is_allowed_origin(origin_header: str | None, *, port: int = 8765, dev_origin: str | None = None) -> bool:
    if not origin_header:
        return False
    origin = origin_header.strip().lower()
    allowed = {
        f"http://127.0.0.1:{port}",
        f"http://localhost:{port}",
    }
    if dev_origin:
        allowed.add(dev_origin.rstrip("/").lower())
    return origin in allowed


def _build_csp(script_hashes: tuple[str, ...]) -> str:
    script_src = "'self'"
    if script_hashes:
        script_src = f"'self' {' '.join(script_hashes)}"
    return (
        f"default-src 'self'; script-src {script_src}; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; worker-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
    )


def _apply_security_headers(response: Response, *, csp: str) -> Response:
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Content-Security-Policy", csp)
    return response


class LoopbackSecurityMiddleware(BaseHTTPMiddleware):
    """Enforce Host allowlist, security headers, and Origin check on mutations."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        port: int,
        dev_origin: str | None = None,
        script_hashes: tuple[str, ...] = (),
    ) -> None:
        super().__init__(app)
        self.port = port
        self.dev_origin = dev_origin
        self.csp = _build_csp(script_hashes)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        host = request.headers.get("host")
        if not is_allowed_host(host, port=self.port):
            from aether.api.app import problem_response

            return _apply_security_headers(
                problem_response(
                    status=403,
                    code="disallowed_host",
                    title="Forbidden Host",
                    detail="Host header is outside the loopback allowlist.",
                    request=request,
                ),
                csp=self.csp,
            )

        if request.method in MUTATING_METHODS:
            origin = request.headers.get("origin")
            if origin is not None and not is_allowed_origin(
                origin,
                port=self.port,
                dev_origin=self.dev_origin,
            ):
                from aether.api.app import problem_response

                return _apply_security_headers(
                    problem_response(
                        status=403,
                        code="disallowed_origin",
                        title="Forbidden Origin",
                        detail="Origin header is outside the allowed loopback origins.",
                        request=request,
                    ),
                    csp=self.csp,
                )

        response = await call_next(request)
        return _apply_security_headers(response, csp=self.csp)


def issue_session(
    *,
    catalog: CatalogRepository,
    provided_token: str | None,
    expected_bootstrap_token: str,
    response: Response,
) -> dict[str, str]:
    if not provided_token or not hmac.compare_digest(provided_token, expected_bootstrap_token):
        raise SecurityBoundaryError("Invalid startup bootstrap token", code="invalid_bootstrap_token")

    session_secret = secrets.token_urlsafe(32)
    csrf_secret = secrets.token_urlsafe(24)
    created = catalog.create_session(session_token=session_secret, csrf_token=csrf_secret)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_secret,
        httponly=True,
        samesite="strict",
        secure=False,  # loopback HTTP localhost
        path="/",
        max_age=24 * 3600,
    )
    return {
        "csrf_token": csrf_secret,
        "expires_at": created["expires_at"],
    }


def require_session(request: Request) -> dict[str, str]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise SecurityBoundaryError("Authentication required; call /api/v1/auth/bootstrap", code="unauthenticated")
    catalog: CatalogRepository = request.app.state.catalog
    session = catalog.validate_session(token)
    if session is None:
        raise SecurityBoundaryError("Session expired or invalid", code="invalid_session")
    return {
        "session_id": str(session["session_id"]),
        "csrf_token_hash": str(session["csrf_token_hash"]),
    }


def require_csrf(
    request: Request,
    session: Annotated[dict[str, str], Depends(require_session)],
    x_csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> dict[str, str]:
    if request.method in MUTATING_METHODS:
        origin = request.headers.get("origin")
        if origin is not None and not is_allowed_origin(
            origin,
            port=request.app.state.settings.port,
            dev_origin=request.app.state.settings.dev_origin,
        ):
            raise SecurityBoundaryError("Disallowed request Origin", code="disallowed_origin")
        if not x_csrf_token:
            raise SecurityBoundaryError("Missing X-CSRF-Token header", code="missing_csrf")
        presented_hash = sha256_bytes(x_csrf_token.encode("utf-8"))
        if not hmac.compare_digest(presented_hash, session["csrf_token_hash"]):
            raise SecurityBoundaryError("Invalid CSRF token", code="invalid_csrf")
    return session
