"""FastAPI application entrypoint for SciPlatform Control Plane."""

from __future__ import annotations

import importlib
import json
import time
import uuid
from collections import defaultdict, deque
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import structlog
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from packages.core_ai import get_capability_graph

from .auth import ensure_local_single_user_workspace, get_current_user
from .config import get_settings
from .db import Base, get_db, get_engine, get_session_factory
from .dependencies import get_plugin_registry
from .edition import APP_VERSION, effective_auth_mode, effective_edition, get_system_capabilities
from .models import Dataset, ObjectBlob, PluginRecord, Project, ProjectMembership, User, WorkflowRun
from .routers import (
    assistant,
    compute,
    datasets,
    plugins,
    projects,
    reports,
    runs,
    workflows,
)

logger = structlog.get_logger(__name__)


def sync_plugins_to_db() -> None:
    registry = get_plugin_registry()
    factory = get_session_factory()
    with factory() as db:
        for p in registry.list_plugins():
            existing = (
                db.query(PluginRecord)
                .filter(PluginRecord.plugin_key == p.key, PluginRecord.version == p.version)
                .first()
            )
            if existing is None:
                db.add(
                    PluginRecord(
                        plugin_key=p.key,
                        version=p.version,
                        domain=p.domain,
                        validation_level=p.validation_level,
                        manifest_json=p.raw_manifest,
                        container_image_digest=p.image,
                        license_spdx=p.license_spdx,
                    )
                )
        db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    settings.workdir_root.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=get_engine())
    sync_plugins_to_db()
    if effective_auth_mode(settings) == "local_single_user":
        with get_session_factory()() as db:
            ensure_local_single_user_workspace(db)
    get_capability_graph()
    logger.info("sciplatform.startup", env=settings.env, edition=effective_edition(settings))
    yield


class SelectiveGZipMiddleware:
    """Apply GZip compression to JSON/text payloads >=500B while skipping SSE event streams."""

    def __init__(self, app: Any, minimum_size: int = 500) -> None:
        self.app = app
        self.gzip = GZipMiddleware(app, minimum_size=minimum_size)

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope.get("type") == "http":
            path = str(scope.get("path") or "")
            headers = {k.lower(): v for k, v in (scope.get("headers") or [])}
            accept = headers.get(b"accept", b"").lower()
            if path.endswith("/logs/stream") or b"text/event-stream" in accept:
                await self.app(scope, receive, send)
                return
        await self.gzip(scope, receive, send)


def _prom_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.env.lower() == "production" and (
        "dev-only" in settings.jwt_secret_key or len(settings.jwt_secret_key) < 32
    ):
        raise RuntimeError(
            "SCIPLATFORM_JWT_SECRET_KEY must be a >=32-byte non-default secret in production."
        )

    app = FastAPI(
        title="SciPlatform Control Plane API",
        version=APP_VERSION,
        description="Clean-room project-centric reproducible scientific computing & provenance API",
        lifespan=lifespan,
    )
    app.add_middleware(SelectiveGZipMiddleware, minimum_size=500)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    auth_windows: dict[str, deque[float]] = defaultdict(deque)
    http_request_counts: dict[tuple[str, str, int], int] = defaultdict(int)
    http_latency_ms_sum: dict[tuple[str, str], float] = defaultdict(float)

    @app.middleware("http")
    async def security_and_rate_limit_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        t0 = time.perf_counter()

        if request.url.path in {"/api/v1/auth/login", "/api/v1/auth/register"} and request.method == "POST":
            client_ip = request.client.host if request.client else "unknown"
            now = time.monotonic()
            window = auth_windows[client_ip]
            while window and now - window[0] > 60.0:
                window.popleft()
            if len(window) >= settings.auth_rate_limit_per_min:
                resp = JSONResponse(
                    status_code=429,
                    media_type="application/problem+json",
                    content={
                        "type": "https://sciplatform.local/errors/429",
                        "title": "Too Many Authentication Requests",
                        "status": 429,
                        "detail": "Rate limit exceeded on authentication endpoint; retry in 60s.",
                        "instance": str(request.url.path),
                    },
                )
                resp.headers["X-Request-ID"] = req_id
                http_request_counts[(request.method, request.url.path, 429)] += 1
                return resp
            window.append(now)

        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        route = request.scope.get("route")
        route_path = getattr(route, "path", request.url.path)
        http_request_counts[(request.method, str(route_path), response.status_code)] += 1
        http_latency_ms_sum[(request.method, str(route_path))] += elapsed_ms

        response.headers.setdefault("X-Request-ID", req_id)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response

    @app.exception_handler(HTTPException)
    async def problem_details_handler(request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            media_type="application/problem+json",
            content={
                "type": f"https://sciplatform.local/errors/{exc.status_code}",
                "title": str(exc.detail),
                "status": exc.status_code,
                "detail": str(exc.detail),
                "instance": str(request.url.path),
            },
        )

    @app.get("/health", tags=["System"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": APP_VERSION, "edition": effective_edition(settings)}

    @app.get("/api/v1/system/capabilities", tags=["System"])
    def system_capabilities() -> dict[str, Any]:
        return get_system_capabilities(get_settings())

    @app.get("/api/v1/system/workspace/export", tags=["System"])
    def export_local_workspace(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> Response:
        user_projects = db.scalars(
            select(Project)
            .join(ProjectMembership, ProjectMembership.project_id == Project.id)
            .where(ProjectMembership.user_id == user.id)
            .order_by(Project.created_at.desc())
        ).all()
        payload = {
            "edition": effective_edition(settings),
            "version": APP_VERSION,
            "user": {"id": user.id, "email": user.email, "full_name": user.full_name},
            "projects": [{"id": p.id, "slug": p.slug, "title": p.title} for p in user_projects],
        }
        return Response(
            content=json.dumps(payload, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="sciplatform-workspace-export.json"'},
        )

    @app.get("/ready", tags=["System"])
    def readiness(db: Session = Depends(get_db)) -> Response:
        checks: dict[str, str] = {}
        ok = True
        try:
            db.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception as exc:
            checks["database"] = f"error: {exc}"
            ok = False

        if settings.storage_backend.lower() == "s3":
            checks["storage"] = (
                "s3_configured" if settings.s3_endpoint_url and settings.s3_bucket else "s3_misconfigured"
            )
            if checks["storage"] != "s3_configured":
                ok = False
        else:
            checks["storage"] = "ok" if settings.storage_dir.exists() else "missing_dir"
            if not settings.storage_dir.exists():
                ok = False

        plugin_count = len(get_plugin_registry().list_plugins())
        checks["plugins"] = f"ok ({plugin_count})" if plugin_count >= 1 else "none_loaded"
        if plugin_count < 1:
            ok = False

        return JSONResponse(
            status_code=200 if ok else 503,
            content={"status": "ready" if ok else "not_ready", "version": APP_VERSION, "checks": checks},
        )

    def _collect_db_telemetry(db: Session) -> tuple[dict[str, int], int, int, int]:
        run_rows = db.execute(
            select(WorkflowRun.status, func.count(WorkflowRun.id)).group_by(WorkflowRun.status)
        ).all()
        runs_by_status = {str(status): int(cnt) for status, cnt in run_rows}
        datasets_total = int(db.scalar(select(func.count(Dataset.id))) or 0)
        cas_objects_total = int(db.scalar(select(func.count(ObjectBlob.sha256))) or 0)
        cas_bytes_total = int(db.scalar(select(func.coalesce(func.sum(ObjectBlob.byte_size), 0))) or 0)
        return runs_by_status, datasets_total, cas_objects_total, cas_bytes_total

    @app.get("/metrics", tags=["System"])
    def prometheus_metrics() -> Response:
        factory = get_session_factory()
        with factory() as db:
            runs_by_status, datasets_total, cas_objects_total, cas_bytes_total = _collect_db_telemetry(db)

        lines = [
            "# HELP sciplatform_build_info Build version info",
            "# TYPE sciplatform_build_info gauge",
            f'sciplatform_build_info{{version="{APP_VERSION}"}} 1',
            "# HELP sciplatform_datasets_total Total registered datasets",
            "# TYPE sciplatform_datasets_total gauge",
            f"sciplatform_datasets_total {datasets_total}",
            "# HELP sciplatform_cas_objects_total Total unique CAS blobs",
            "# TYPE sciplatform_cas_objects_total gauge",
            f"sciplatform_cas_objects_total {cas_objects_total}",
            "# HELP sciplatform_cas_bytes_total Total unique CAS bytes",
            "# TYPE sciplatform_cas_bytes_total gauge",
            f"sciplatform_cas_bytes_total {cas_bytes_total}",
            "# HELP sciplatform_workflow_runs_total Workflow runs partitioned by status",
            "# TYPE sciplatform_workflow_runs_total gauge",
        ]
        for st in sorted(runs_by_status):
            lines.append(f'sciplatform_workflow_runs_total{{status="{_prom_escape(st)}"}} {runs_by_status[st]}')

        lines.extend(
            [
                "# HELP sciplatform_http_requests_total Total HTTP requests handled",
                "# TYPE sciplatform_http_requests_total counter",
            ]
        )
        for (method, path, code), count in sorted(http_request_counts.items()):
            lines.append(
                f'sciplatform_http_requests_total{{method="{_prom_escape(method)}",'
                f'path="{_prom_escape(path)}",status="{code}"}} {count}'
            )

        lines.extend(
            [
                "# HELP sciplatform_http_request_duration_ms_sum Cumulative HTTP latency in milliseconds",
                "# TYPE sciplatform_http_request_duration_ms_sum counter",
            ]
        )
        for (method, path), total_ms in sorted(http_latency_ms_sum.items()):
            lines.append(
                f'sciplatform_http_request_duration_ms_sum{{method="{_prom_escape(method)}",'
                f'path="{_prom_escape(path)}"}} {total_ms:.3f}'
            )

        body = "\n".join(lines) + "\n"
        return Response(content=body, media_type="text/plain; version=0.0.4; charset=utf-8")

    @app.get("/api/v1/system/telemetry", tags=["System"])
    def system_telemetry(
        _user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict[str, Any]:
        runs_by_status, datasets_total, cas_objects_total, cas_bytes_total = _collect_db_telemetry(db)
        return {
            "version": APP_VERSION,
            "http_requests_total": sum(http_request_counts.values()),
            "runs_by_status": runs_by_status,
            "datasets_total": datasets_total,
            "cas_objects_total": cas_objects_total,
            "cas_bytes_total": cas_bytes_total,
        }

    if effective_edition(settings) != "oss":
        for mod_name in ("auth", "collaboration", "admin"):
            router_mod = importlib.import_module(f".routers.{mod_name}", package="applications.api")
            app.include_router(router_mod.router)

    app.include_router(projects.router)
    app.include_router(workflows.router)
    app.include_router(datasets.router)
    app.include_router(compute.router)
    app.include_router(assistant.router)
    app.include_router(plugins.router)
    app.include_router(runs.router)
    app.include_router(reports.router)

    if settings.serve_web_dist:
        dist_dir = Path("applications/web/dist").resolve()
        index_html = dist_dir / "index.html"
        assets_dir = dist_dir / "assets"
        if index_html.is_file():
            if assets_dir.is_dir():
                app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="web_assets")

            @app.get("/", include_in_schema=False)
            def serve_spa_root() -> FileResponse:
                return FileResponse(index_html)

    return app


app = create_app()
