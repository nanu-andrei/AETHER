"""FastAPI loopback application factory, ProblemDetails handlers, and static UI hosting."""

from __future__ import annotations

import base64
import hashlib
import mimetypes
import os
import re
import secrets
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from aether import __version__
from aether.api.auth import LoopbackSecurityMiddleware
from aether.api.routes import (
    experiments,
    health,
    manuscript,
    memory,
    papers,
    projects,
    retrieval,
    runs,
    style,
)
from aether.config.settings import Settings
from aether.domain.errors import AetherError, StaleApprovalError
from aether.domain.ids import new_uuid
from aether.domain.schemas import ProblemDetails
from aether.services.experiments import ExperimentAppService
from aether.services.manuscript import ManuscriptAppService
from aether.services.memory import MemoryAppService
from aether.services.papers import PaperService
from aether.services.projects import ProjectService
from aether.services.retrieval import RetrievalAppService
from aether.services.runs import RunService
from aether.services.style import StyleAppService
from aether.storage.paths import safe_resolve_under


def problem_response(
    *,
    status: int,
    code: str,
    title: str,
    detail: str,
    request: Request,
    retryable: bool = False,
    field_errors: dict[str, str] | None = None,
) -> JSONResponse:
    req_id = getattr(request.state, "request_id", None) or new_uuid()
    body = ProblemDetails(
        title=title,
        status=status,
        code=code,
        detail=detail,
        request_id=req_id,
        retryable=retryable,
        field_errors=field_errors,
    )
    return JSONResponse(
        status_code=status,
        content=body.model_dump(mode="json"),
        media_type="application/problem+json",
    )


_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_INLINE_SCRIPT_RE = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.DOTALL | re.IGNORECASE)
_NEXT_RSC_PAGE_RE = re.compile(r"^(.*/)?(__next\.[A-Za-z0-9_.-]+)\.__PAGE__\.txt$")


class _ObservatoryStaticFiles(StaticFiles):
    """StaticFiles wrapper resolving Next.js nested RSC __PAGE__.txt payloads safely."""

    def lookup_path(self, path: str) -> tuple[str, os.stat_result | None]:
        full_path, stat_result = super().lookup_path(path)
        if stat_result is not None:
            return full_path, stat_result
        rel_norm = path.replace("\\", "/").lstrip("/")
        rsc_match = _NEXT_RSC_PAGE_RE.fullmatch(rel_norm)
        if rsc_match and self.directory is not None:
            prefix = rsc_match.group(1) or ""
            segment_dir = rsc_match.group(2)
            alt_rel = f"{prefix}{segment_dir}/__PAGE__.txt"
            try:
                candidate = safe_resolve_under(Path(str(self.directory)), alt_rel)
                if candidate.is_file():
                    return super().lookup_path(os.path.normpath(alt_rel))
            except AetherError:
                pass
        return full_path, stat_result


def _register_safe_mimetypes() -> None:
    """Override polluted Windows Registry MIME mappings for static web bundles under nosniff."""
    mimetypes.init()
    for mime, ext in (
        ("application/javascript", ".js"),
        ("application/javascript", ".mjs"),
        ("text/css", ".css"),
        ("application/json", ".json"),
        ("image/svg+xml", ".svg"),
        ("font/woff2", ".woff2"),
        ("font/woff", ".woff"),
        ("application/wasm", ".wasm"),
    ):
        mimetypes.add_type(mime, ext, strict=True)


def _collect_static_script_hashes(static_out: Path) -> tuple[str, ...]:
    """Compute SHA-256 CSP tokens for inline scripts emitted by Next.js static export."""
    if not static_out.is_dir():
        return ()
    tokens: set[str] = set()
    for html_file in static_out.rglob("*.html"):
        try:
            text = html_file.read_text(encoding="utf-8")
        except OSError:
            continue
        for match in _INLINE_SCRIPT_RE.finditer(text):
            body = match.group(1)
            if not body:
                continue
            digest = hashlib.sha256(body.encode("utf-8")).digest()
            b64 = base64.b64encode(digest).decode("ascii")
            tokens.add(f"'sha256-{b64}'")
    return tuple(sorted(tokens))


def create_app(
    settings: Settings | None = None,
    *,
    bootstrap_token: str | None = None,
    repo_root: Path | None = None,
) -> FastAPI:
    cfg = settings or Settings()
    _register_safe_mimetypes()
    root = (repo_root or Path.cwd()).resolve()
    project_service = ProjectService(cfg, repo_root=root)
    project_service.ensure_catalog()

    app = FastAPI(
        title="AETHER Local Research API",
        version=__version__,
        openapi_url="/api/v1/openapi.json",
        docs_url=None,
        redoc_url=None,
    )
    app.state.settings = cfg
    app.state.repo_root = root
    app.state.project_service = project_service
    app.state.run_service = RunService(cfg, repo_root=root)
    app.state.paper_service = PaperService(cfg, repo_root=root)
    app.state.retrieval_service = RetrievalAppService(cfg, repo_root=root)
    app.state.experiment_service = ExperimentAppService(cfg, repo_root=root)
    app.state.manuscript_service = ManuscriptAppService(cfg, repo_root=root)
    app.state.memory_service = MemoryAppService(cfg, repo_root=root)
    app.state.style_service = StyleAppService(cfg, repo_root=root)
    app.state.catalog = project_service.catalog
    app.state.bootstrap_token = bootstrap_token or secrets.token_urlsafe(32)

    static_out = root / "web" / "out"
    script_hashes = _collect_static_script_hashes(static_out)

    app.add_middleware(
        LoopbackSecurityMiddleware,
        port=cfg.port,
        dev_origin=cfg.dev_origin,
        script_hashes=script_hashes,
    )

    @app.middleware("http")
    async def attach_request_id(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        candidate_id = request.headers.get("x-request-id") or ""
        req_id = candidate_id if _REQUEST_ID_RE.fullmatch(candidate_id) else new_uuid()
        request.state.request_id = req_id
        response = await call_next(request)
        response.headers.setdefault("X-Request-ID", req_id)
        return response

    @app.exception_handler(AetherError)
    async def handle_aether_error(request: Request, exc: AetherError) -> JSONResponse:
        field_errors: dict[str, str] | None = None
        if isinstance(exc, StaleApprovalError) and exc.current_target_hash:
            field_errors = {"current_target_hash": exc.current_target_hash}
        return problem_response(
            status=exc.status_code,
            code=exc.code,
            title=exc.code.replace("_", " ").title(),
            detail=exc.message,
            request=request,
            retryable=exc.retryable,
            field_errors=field_errors,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = {
            ".".join(str(p) for p in err.get("loc", ())): str(err.get("msg", "invalid"))
            for err in exc.errors()
        }
        return problem_response(
            status=422,
            code="validation_error",
            title="Validation Error",
            detail="Request validation failed.",
            request=request,
            field_errors=fields,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return problem_response(
            status=exc.status_code,
            code=f"http_{exc.status_code}",
            title="Request Failed",
            detail=str(exc.detail),
            request=request,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, _exc: Exception) -> JSONResponse:
        return problem_response(
            status=500,
            code="internal_error",
            title="Internal Server Error",
            detail="An unexpected internal error occurred.",
            request=request,
        )

    app.include_router(health.router)
    app.include_router(projects.router)
    app.include_router(runs.router)
    app.include_router(papers.router)
    app.include_router(retrieval.router)
    app.include_router(experiments.router)
    app.include_router(manuscript.router)
    app.include_router(memory.router)
    app.include_router(style.router)

    @app.api_route(
        "/api/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    async def api_not_found(request: Request, path: str) -> JSONResponse:
        return problem_response(
            status=404,
            code="api_route_not_found",
            title="API Route Not Found",
            detail=f"No API handler exists for /api/{path}",
            request=request,
        )

    if static_out.is_dir():
        app.mount("/", _ObservatoryStaticFiles(directory=str(static_out), html=True), name="static-ui")

        @app.exception_handler(404)
        async def handle_static_404(
            request: Request,
            exc: StarletteHTTPException,
        ) -> Response:
            if request.url.path.startswith("/api/"):
                return problem_response(
                    status=404,
                    code="api_route_not_found",
                    title="API Route Not Found",
                    detail="Requested API resource was not found.",
                    request=request,
                )
            fallback_404 = static_out / "404.html"
            if fallback_404.is_file():
                return FileResponse(fallback_404, status_code=404)
            return problem_response(
                status=404,
                code="page_not_found",
                title="Page Not Found",
                detail="Requested static page was not found.",
                request=request,
            )

    return app
