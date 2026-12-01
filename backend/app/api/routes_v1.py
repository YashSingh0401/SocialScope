"""Authenticated /v1/workspaces/{wid} API boundary, auth/invites, cursor-paginated evidence, and report exports."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field

from backend.app.schemas.event import CanonicalEvent
from backend.app.services.auth import (
    accept_invite,
    authenticate_user,
    create_invite,
    create_session_for_user,
    create_workspace,
    get_membership,
    has_role,
    list_user_workspaces,
    register_user,
    resolve_session,
    revoke_session,
)
from backend.app.services.datasets import (
    cancel_job,
    create_dataset,
    get_dataset,
    get_job,
    list_datasets,
    submit_version_import,
)
from backend.app.services.exports import create_export_job, download_export, get_export_job
from backend.app.services.investigations import (
    create_or_update_investigation,
    get_investigation,
    list_investigations,
    record_investigation_decision,
)
from backend.app.services.rate_limit import rate_limiter
from backend.app.services.scoped_reads import (
    get_scoped_evidence,
    get_scoped_overview,
    get_scoped_platform_analysis,
)
from backend.app.services.snapshots import (
    get_published_run,
    read_alerts_snapshot,
    read_network_snapshot,
    read_topics_snapshot,
    read_trends_snapshot,
)

v1_router = APIRouter(prefix="/v1", tags=["v1 Authenticated API"])


# --- Request Models ---

class SessionLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=4, max_length=200)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(min_length=3, max_length=200)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=6, max_length=200)


class WorkspaceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    workspace_id: str | None = Field(default=None, min_length=2, max_length=64)


class InviteCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: str = Field(min_length=3, max_length=200)
    role: Literal["viewer", "analyst", "admin"] = "analyst"


class DatasetCreateV1Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)


class VersionImportV1Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    events: list[CanonicalEvent] = Field(min_length=1, max_length=1000)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=256)


class InvestigationCreateV1Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str | None = Field(default=None, min_length=1, max_length=128)
    alert_id: str = Field(default="general", min_length=1, max_length=128)
    topic: str = Field(default="General Scope", min_length=1, max_length=300)
    verdict: str = Field(default="INVESTIGATING", min_length=1, max_length=64)
    notes: str = Field(default="", max_length=5000)


class DecisionV1Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: str = Field(min_length=1, max_length=64)
    note: str = Field(default="", max_length=5000)
    expected_revision: int = Field(ge=1)


class ReportCreateV1Request(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    dataset_version: str | None = None
    investigation_id: str | None = None
    alert_id: str | None = None
    analysis_window: str = "UTC"
    sections: list[str] | None = None
    format: Literal["markdown", "json"] = "markdown"


# --- Auth & Workspace Dependencies ---

def _extract_token(
    authorization: str | None = Header(default=None),
    x_session_token: str | None = Header(default=None, alias="X-Session-Token"),
    ss_session: str | None = Cookie(default=None),
) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    if x_session_token:
        return x_session_token.strip()
    if ss_session:
        return ss_session.strip()
    return None


def require_user(token: str | None = Depends(_extract_token)) -> dict:
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required; missing session token.")
    user = resolve_session(token)
    if not user:
        raise HTTPException(status_code=401, detail="Session is invalid or expired.")
    return user


def workspace_guard(minimum_role: str = "viewer"):
    def _dep(wid: str, request: Request, user: dict = Depends(require_user)) -> dict:
        membership = get_membership(wid, user["user_id"])
        if not membership:
            raise HTTPException(status_code=403, detail=f"Forbidden: no membership in workspace '{wid}'.")
        if not has_role(membership, minimum_role):
            raise HTTPException(
                status_code=403,
                detail=f"Forbidden: requires '{minimum_role}' role in workspace '{wid}'.",
            )
        allowed, retry_after = rate_limiter.check(f"{wid}:{user['user_id']}")
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail=f"Rate limit exceeded for workspace '{wid}'. Retry after {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )
        return {"user": user, "membership": membership, "workspace_id": wid}

    return _dep


def _validate_utc_window(since: datetime | None, until: datetime | None):
    for value in (since, until):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise HTTPException(status_code=422, detail="Time filters (since, until) must include an explicit UTC/offset timezone.")
    if since is not None and until is not None and since >= until:
        raise HTTPException(status_code=422, detail="'since' must precede 'until'.")


# --- Auth & Workspace Endpoints ---

@v1_router.post("/auth/register", status_code=201)
def register_endpoint(payload: RegisterRequest):
    try:
        user = register_user(payload.email, payload.display_name, payload.password)
        sess = create_session_for_user(user["user_id"])
        return {**sess, "user": user, "workspaces": list_user_workspaces(user["user_id"])}
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@v1_router.post("/auth/session")
def login_endpoint(payload: SessionLoginRequest):
    auth = authenticate_user(payload.email, payload.password)
    if not auth:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    workspaces = list_user_workspaces(auth["user"]["user_id"])
    return {**auth, "workspaces": workspaces}


@v1_router.delete("/auth/session")
def logout_endpoint(token: str | None = Depends(_extract_token)):
    if token:
        revoke_session(token)
    return {"status": "signed_out"}


@v1_router.get("/auth/me")
def me_endpoint(user: dict = Depends(require_user)):
    return {"user": user, "workspaces": list_user_workspaces(user["user_id"])}


@v1_router.get("/workspaces")
def list_workspaces_endpoint(user: dict = Depends(require_user)):
    return {"items": list_user_workspaces(user["user_id"])}


@v1_router.post("/workspaces", status_code=201)
def create_workspace_endpoint(payload: WorkspaceCreateRequest, user: dict = Depends(require_user)):
    try:
        return create_workspace(payload.name, user["user_id"], workspace_id=payload.workspace_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@v1_router.post("/workspaces/{wid}/invites", status_code=201)
def create_invite_endpoint(
    payload: InviteCreateRequest,
    ctx: dict = Depends(workspace_guard("admin")),
):
    try:
        return create_invite(
            workspace_id=ctx["workspace_id"],
            email=payload.email,
            role=payload.role,
            created_by=ctx["user"]["user_id"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@v1_router.post("/invites/{token}/accept")
def accept_invite_endpoint(token: str, user: dict = Depends(require_user)):
    try:
        return accept_invite(token, user["user_id"], user["email"])
    except KeyError:
        raise HTTPException(status_code=404, detail="Invite token not found.")
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


# --- Workspace-Scoped Datasets & Jobs ---

@v1_router.post("/workspaces/{wid}/datasets", status_code=201)
def create_dataset_v1(payload: DatasetCreateV1Request, ctx: dict = Depends(workspace_guard("analyst"))):
    try:
        return create_dataset(payload.name, payload.description, workspace_id=ctx["workspace_id"])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@v1_router.get("/workspaces/{wid}/datasets")
def list_datasets_v1(ctx: dict = Depends(workspace_guard("viewer"))):
    return {"workspace_id": ctx["workspace_id"], "items": list_datasets(ctx["workspace_id"])}


@v1_router.get("/workspaces/{wid}/datasets/{dataset_id}")
def get_dataset_v1(dataset_id: str, ctx: dict = Depends(workspace_guard("viewer"))):
    ds = get_dataset(dataset_id, workspace_id=ctx["workspace_id"])
    if not ds:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    return ds


@v1_router.post("/workspaces/{wid}/datasets/{dataset_id}/versions/imports", status_code=202)
def import_version_v1(
    dataset_id: str,
    payload: VersionImportV1Request,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: dict = Depends(workspace_guard("analyst")),
):
    key = idempotency_key_header or payload.idempotency_key
    try:
        return submit_version_import(
            dataset_id=dataset_id,
            events=payload.events,
            idempotency_key=key,
            workspace_id=ctx["workspace_id"],
        )
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@v1_router.get("/workspaces/{wid}/jobs/{job_id}")
def get_job_v1(job_id: str, ctx: dict = Depends(workspace_guard("viewer"))):
    job = get_job(job_id, workspace_id=ctx["workspace_id"])
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return job


@v1_router.post("/workspaces/{wid}/jobs/{job_id}/cancel")
def cancel_job_v1(job_id: str, ctx: dict = Depends(workspace_guard("analyst"))):
    job = cancel_job(job_id, workspace_id=ctx["workspace_id"])
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return job


# --- Workspace-Scoped Read APIs ---

@v1_router.get("/workspaces/{wid}/analytics/overview")
def overview_v1(
    dataset_version: str = Query(..., min_length=1),
    since: datetime | None = None,
    until: datetime | None = None,
    platform: str | None = None,
    language: str | None = None,
    sentiment: str | None = None,
    ctx: dict = Depends(workspace_guard("viewer")),
):
    _validate_utc_window(since, until)
    try:
        return get_scoped_overview(
            workspace_id=ctx["workspace_id"],
            dataset_version=dataset_version,
            since=since,
            until=until,
            platform=platform,
            language=language,
            sentiment=sentiment,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@v1_router.get("/workspaces/{wid}/analytics/platforms/{platform}")
def platform_v1(
    platform: str,
    dataset_version: str = Query(..., min_length=1),
    since: datetime | None = None,
    until: datetime | None = None,
    ctx: dict = Depends(workspace_guard("viewer")),
):
    _validate_utc_window(since, until)
    try:
        return get_scoped_platform_analysis(
            workspace_id=ctx["workspace_id"],
            platform=platform,
            dataset_version=dataset_version,
            since=since,
            until=until,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@v1_router.get("/workspaces/{wid}/topics")
def topics_v1(
    dataset_version: str = Query(..., min_length=1),
    since: datetime | None = None,
    until: datetime | None = None,
    ctx: dict = Depends(workspace_guard("viewer")),
):
    _validate_utc_window(since, until)
    run = get_published_run(dataset_version, workspace_id=ctx["workspace_id"])
    if not run:
        return {
            "workspace_id": ctx["workspace_id"],
            "dataset_version": dataset_version,
            "topics": [],
            "total_events": 0,
            "noise_count": 0,
            "served_from": "empty",
        }
    return read_topics_snapshot(run)


@v1_router.get("/workspaces/{wid}/trends")
def trends_v1(
    dataset_version: str = Query(..., min_length=1),
    since: datetime | None = None,
    until: datetime | None = None,
    ctx: dict = Depends(workspace_guard("viewer")),
):
    _validate_utc_window(since, until)
    run = get_published_run(dataset_version, workspace_id=ctx["workspace_id"])
    if not run:
        return {
            "workspace_id": ctx["workspace_id"],
            "dataset_version": dataset_version,
            "timeline": [],
            "has_active_spike": False,
            "spike_alerts": [],
            "served_from": "empty",
        }
    return read_trends_snapshot(run)


@v1_router.get("/workspaces/{wid}/network")
def network_v1(
    dataset_version: str = Query(..., min_length=1),
    since: datetime | None = None,
    until: datetime | None = None,
    ctx: dict = Depends(workspace_guard("viewer")),
):
    _validate_utc_window(since, until)
    run = get_published_run(dataset_version, workspace_id=ctx["workspace_id"])
    if not run:
        return {
            "workspace_id": ctx["workspace_id"],
            "dataset_version": dataset_version,
            "elements": {"nodes": [], "edges": []},
            "metrics": {"total_nodes": 0, "total_edges": 0, "communities_count": 0, "top_influencers": [], "bridge_nodes": []},
            "explicit_edges_count": 0,
            "inferred_edges_count": 0,
            "missing_actors_count": 0,
            "served_from": "empty",
        }
    snap = read_network_snapshot(run)
    return snap or {"elements": {"nodes": [], "edges": []}, "metrics": {}, "served_from": "empty"}


@v1_router.get("/workspaces/{wid}/alerts")
def alerts_v1(
    dataset_version: str = Query(..., min_length=1),
    since: datetime | None = None,
    until: datetime | None = None,
    ctx: dict = Depends(workspace_guard("viewer")),
):
    _validate_utc_window(since, until)
    run = get_published_run(dataset_version, workspace_id=ctx["workspace_id"])
    if not run:
        return {
            "workspace_id": ctx["workspace_id"],
            "dataset_version": dataset_version,
            "alerts": [],
            "total_alerts": 0,
            "served_from": "empty",
        }
    return read_alerts_snapshot(run)


@v1_router.get("/workspaces/{wid}/evidence")
def evidence_v1(
    dataset_version: str = Query(..., min_length=1),
    since: datetime | None = None,
    until: datetime | None = None,
    platform: str | None = None,
    language: str | None = None,
    sentiment: str | None = None,
    cursor: str | None = None,
    limit: int = Query(25, ge=1, le=200),
    ctx: dict = Depends(workspace_guard("viewer")),
):
    _validate_utc_window(since, until)
    try:
        return get_scoped_evidence(
            workspace_id=ctx["workspace_id"],
            dataset_version=dataset_version,
            since=since,
            until=until,
            platform=platform,
            language=language,
            sentiment=sentiment,
            cursor=cursor,
            limit=limit,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


# --- Workspace-Scoped Investigations & Decision Concurrency ---

@v1_router.get("/workspaces/{wid}/investigations")
def list_investigations_v1(ctx: dict = Depends(workspace_guard("viewer"))):
    return {"workspace_id": ctx["workspace_id"], "investigations": list_investigations(ctx["workspace_id"])}


@v1_router.get("/workspaces/{wid}/investigations/{inv_id}")
def get_investigation_v1(inv_id: str, ctx: dict = Depends(workspace_guard("viewer"))):
    inv = get_investigation(inv_id, workspace_id=ctx["workspace_id"])
    if not inv:
        raise HTTPException(status_code=404, detail=f"Investigation '{inv_id}' not found")
    return inv


@v1_router.post("/workspaces/{wid}/investigations", status_code=201)
def create_investigation_v1(
    payload: InvestigationCreateV1Request,
    ctx: dict = Depends(workspace_guard("analyst")),
):
    try:
        entry = create_or_update_investigation(
            {
                "id": payload.id,
                "alert_id": payload.alert_id,
                "topic": payload.topic,
                "verdict": payload.verdict,
                "analyst": ctx["user"]["display_name"],
                "notes": payload.notes,
            },
            workspace_id=ctx["workspace_id"],
        )
        return {"status": "logged", "entry": entry}
    except PermissionError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@v1_router.post("/workspaces/{wid}/investigations/{inv_id}/decisions")
def record_decision_v1(
    inv_id: str,
    payload: DecisionV1Request,
    ctx: dict = Depends(workspace_guard("analyst")),
):
    try:
        updated = record_investigation_decision(
            investigation_id=inv_id,
            decision=payload.decision,
            note=payload.note,
            expected_revision=payload.expected_revision,
            analyst=ctx["user"]["display_name"],
            workspace_id=ctx["workspace_id"],
        )
        return {"status": "recorded", "entry": updated}
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Investigation '{inv_id}' not found")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


# --- Version-Pinned Report Export Jobs ---

@v1_router.post("/workspaces/{wid}/reports", status_code=201)
def create_report_v1(
    payload: ReportCreateV1Request,
    ctx: dict = Depends(workspace_guard("analyst")),
):
    return create_export_job(
        workspace_id=ctx["workspace_id"],
        user_id=ctx["user"]["user_id"],
        dataset_version=payload.dataset_version,
        investigation_id=payload.investigation_id,
        alert_id=payload.alert_id,
        analysis_window=payload.analysis_window,
        sections=payload.sections,
        export_format=payload.format,
    )


@v1_router.get("/workspaces/{wid}/reports/{export_id}")
def get_report_v1(export_id: str, ctx: dict = Depends(workspace_guard("viewer"))):
    job = get_export_job(ctx["workspace_id"], export_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Export '{export_id}' not found")
    return job


@v1_router.get("/workspaces/{wid}/reports/{export_id}/download")
def download_report_v1(
    export_id: str,
    token: str = Query(..., min_length=1),
    ctx: dict = Depends(workspace_guard("viewer")),
):
    try:
        res = download_export(ctx["workspace_id"], export_id, token)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Export '{export_id}' not found")
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    if res["format"] == "json":
        return JSONResponse(content={"export_id": res["export_id"], "content": res["content"]})
    return PlainTextResponse(content=res["content"], media_type="text/markdown")
