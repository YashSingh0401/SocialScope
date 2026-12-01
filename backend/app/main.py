"""SocialScope API entry point. Start from the repository root."""

import os
from pathlib import Path
from uuid import uuid4

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.app.api.routes_analytics import router as analytics_router
from backend.app.api.routes_datasets import router as dataset_router
from backend.app.api.routes_events import router
from backend.app.api.routes_replays import router as replay_router
from backend.app.api.routes_v1 import v1_router
from backend.app.db.connection import connect

ALLOW_LEGACY_ROUTES = os.environ.get("ALLOW_LEGACY_ROUTES", "true").lower() == "true"

app = FastAPI(
    title="SocialScope API",
    version="1.0.0",
    description="Social-media intelligence backend: authenticated workspaces, durable workers, replay, multilingual enrichment, and analytics.",
)


@app.middleware("http")
async def attach_request_id(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or f"req_{uuid4().hex[:12]}"
    request.state.request_id = req_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = req_id
    return response


# Always mount authenticated /v1 routes
app.include_router(v1_router)

# Keep local v0.3/legacy routes available when ALLOW_LEGACY_ROUTES=true
if ALLOW_LEGACY_ROUTES:
    app.include_router(router)
    app.include_router(replay_router)
    app.include_router(analytics_router)
    app.include_router(dataset_router)


def _req_id(request: Request) -> str:
    return getattr(request.state, "request_id", f"req_{uuid4().hex[:12]}")


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "request_id": _req_id(request)},
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    # Strip raw 'input' payloads so source event data is never echoed in error bodies.
    sanitized = [
        {"loc": err.get("loc"), "msg": err.get("msg"), "type": err.get("type")}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"detail": sanitized, "request_id": _req_id(request)},
    )


@app.exception_handler(psycopg.Error)
@app.exception_handler(RuntimeError)
async def database_error(request: Request, exc: Exception):
    return JSONResponse(
        status_code=503,
        content={"detail": "Database operation unavailable", "request_id": _req_id(request)},
    )


@app.get("/ready", tags=["System"])
def ready():
    try:
        with connect() as conn:
            conn.execute("SELECT event_id FROM events LIMIT 0")
            conn.execute("SELECT replay_id FROM replay_jobs LIMIT 0")
            conn.execute("SELECT event_id FROM event_annotations LIMIT 0")
            conn.execute("SELECT investigation_id FROM investigations LIMIT 0")
            conn.execute("SELECT job_id FROM analysis_jobs LIMIT 0")
            conn.execute("SELECT run_id FROM model_runs LIMIT 0")
            conn.execute("SELECT workspace_id FROM workspaces LIMIT 0")
            conn.execute("SELECT export_id FROM export_jobs LIMIT 0")
        return {"status": "ready"}
    except (psycopg.Error, RuntimeError):
        return JSONResponse(status_code=503, content={"status": "not_ready"})


@app.get("/health", tags=["System"])
def health() -> dict[str, str]:
    """Liveness only; this does not claim database readiness."""
    return {"status": "ok", "service": "socialscope-api", "stage": "v1"}


# Built dashboard shares the API origin; build before starting the application.
frontend_dist = Path(__file__).resolve().parents[2] / "frontend/dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="dashboard")
