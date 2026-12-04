"""FastAPI assembly: middleware, error handlers, API and negotiated screens."""

from __future__ import annotations

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.adapters.db import Database
from app.adapters.http import html_fallback
from app.adapters.http.api import build_api_router
from app.adapters.http.errors import ApiError
from app.adapters.http.negotiate import VARY_VALUE, client_kind, is_terminal_client
from app.adapters.http.terminal import build_terminal_router
from app.adapters.http.terminal import render_root as render_terminal_root
from app.adapters.llm.gardien_llm import GuardianLLM
from app.adapters.mcp.server import build_mcp_server
from app.adapters.museum_loader import load_museum
from app.adapters.obs.admin import build_admin_router
from app.adapters.obs.logger import (
    Observability,
    configure_observability,
    get_request_id,
    set_request_id,
)
from app.adapters.render.text import wrap
from app.adapters.services import GuardianService, MuseumService, Services
from app.config import Settings
from app.domain.museum import MuseumDataError

INTERNAL_ERROR_MESSAGE = "Erreur interne du musée. Signalez le request-id ci-dessous."


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application, failing loudly if the frozen dataset is invalid."""
    resolved = settings or Settings.from_env()
    obs = configure_observability(resolved.db_path, secrets=resolved.secrets())
    db = Database(resolved.db_path, obs=obs)
    try:
        museum = load_museum(resolved.museum_path)
    except MuseumDataError as exc:
        obs.critical(
            component="domain",
            operation="museum:load",
            message="Frozen museum dataset failed validation; refusing to start",
            exc=exc,
        )
        raise
    db.purge_errors()
    museum_service = MuseumService(museum, db)
    guardian_service = GuardianService(db=db, obs=obs, llm=GuardianLLM(resolved, obs))
    services = Services(
        settings=resolved,
        obs=obs,
        db=db,
        museum=museum,
        museum_service=museum_service,
        guardian_service=guardian_service,
    )
    mcp = build_mcp_server(services)
    mcp_app = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with mcp.session_manager.run():
            yield

    app = FastAPI(
        title=museum.title,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.services = services
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    _install_middleware(app, services)
    _install_handlers(app, services)
    app.include_router(build_api_router(museum_service, guardian_service))
    app.include_router(build_terminal_router(services))
    app.include_router(build_admin_router(services))
    app.router.routes.extend(mcp_app.routes)
    _install_root(app, services)
    _install_static(app, services)
    return app


def _install_middleware(app: FastAPI, services: Services) -> None:
    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid4().hex
        set_request_id(request_id)
        request.state.request_id = request_id
        request.state.started_at = time.perf_counter()
        response = await call_next(request)
        duration_ms = _duration_ms(request)
        response.headers["X-Request-Id"] = request_id
        response.headers["Vary"] = VARY_VALUE
        if response.status_code >= 400:
            _log_http_error(services.obs, request, response.status_code, duration_ms, request_id)
        return response


def _duration_ms(request: Request) -> int:
    started = getattr(request.state, "started_at", None)
    if started is None:
        return 0
    return int((time.perf_counter() - started) * 1000)


def _log_http_error(
    obs: Observability,
    request: Request,
    status: int,
    duration_ms: int,
    request_id: str,
) -> None:
    path = request.url.path
    component: Literal["api", "mcp", "terminal", "http"]
    if path.startswith("/api"):
        component = "api"
    elif path.startswith("/mcp"):
        component = "mcp"
    elif is_terminal_client(request):
        component = "terminal"
    else:
        component = "http"
    obs.log(
        level="ERROR" if status >= 500 else "WARNING",
        component=component,
        operation=f"{request.method} {path}",
        message=f"{status} {request.method} {path}",
        request_id=request_id,
        client_kind=client_kind(request),
        http_status=status,
        duration_ms=duration_ms,
    )


def _install_handlers(app: FastAPI, services: Services) -> None:
    @app.exception_handler(ApiError)
    async def api_error_handler(request: Request, exc: ApiError) -> Response:
        return _json_error(exc.status_code, exc.code, exc.message, request)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> Response:
        message = "; ".join(
            f"{'.'.join(str(part) for part in error.get('loc', ()))}: {error.get('msg', '')}"
            for error in exc.errors()
        )[:500]
        if request.url.path.startswith("/api"):
            return _json_error(422, "validation_error", message, request)
        return _plain_error(422, message, request)

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request, exc: StarletteHTTPException
    ) -> Response:
        detail = str(exc.detail)
        if request.url.path.startswith("/api"):
            code = {
                401: "unauthorized",
                404: "not_found",
                405: "method_not_allowed",
            }.get(exc.status_code, "http_error")
            return _json_error(exc.status_code, code, detail, request)
        if is_terminal_client(request):
            return _plain_error(exc.status_code, detail, request)
        return HTMLResponse(
            html_fallback.render_error(exc.status_code, detail, _request_id(request)),
            status_code=exc.status_code,
            headers=_response_headers(request),
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> Response:
        request_id = _request_id(request)
        services.obs.error(
            component="http",
            operation=f"{request.method} {request.url.path}",
            message="Unhandled application exception",
            exc=exc,
            request_id=request_id,
            client_kind=client_kind(request),
            http_status=500,
            duration_ms=_duration_ms(request),
        )
        if is_terminal_client(request):
            return _plain_error(500, INTERNAL_ERROR_MESSAGE, request)
        return HTMLResponse(
            html_fallback.render_error(500, INTERNAL_ERROR_MESSAGE, request_id),
            status_code=500,
            headers=_response_headers(request),
        )


def _json_error(status: int, code: str, message: str, request: Request) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers=_response_headers(request),
    )


def _plain_error(status: int, message: str, request: Request) -> PlainTextResponse:
    request_id = _request_id(request)
    lines = [
        f"ERREUR {status}",
        "",
        *wrap(message, 78),
        "",
        "Commandes : /salles /registre /verification",
        f"request-id : {request_id}",
    ]
    return PlainTextResponse(
        "\n".join(lines),
        status_code=status,
        headers=_response_headers(request),
    )


def _response_headers(request: Request) -> dict[str, str]:
    return {
        "X-Request-Id": _request_id(request),
        "Vary": VARY_VALUE,
    }


def _request_id(request: Request) -> str:
    return get_request_id() or getattr(request.state, "request_id", "") or uuid4().hex


def _install_root(app: FastAPI, services: Services) -> None:
    @app.get("/", response_class=HTMLResponse)
    def root(request: Request) -> Response:
        if is_terminal_client(request):
            return PlainTextResponse(
                render_terminal_root(services, _request_id(request)),
                headers=_response_headers(request),
            )
        index = services.settings.web_dir / "index.html"
        if index.is_file():
            return FileResponse(index, headers=_response_headers(request))
        return HTMLResponse(
            html_fallback.render_landing(services.museum, _request_id(request)),
            headers=_response_headers(request),
        )


def _install_static(app: FastAPI, services: Services) -> None:
    web_dir = services.settings.web_dir
    if (web_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")


def __getattr__(name: str) -> FastAPI:
    if name == "app":
        application = create_app()
        globals()["app"] = application
        return application
    raise AttributeError(name)


def run() -> None:
    """Run the production uvicorn process."""
    import os

    import uvicorn

    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("app.main:app", host=host, port=port)
