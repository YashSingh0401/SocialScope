"""Dataset creation, immutable versioned imports (202 + job_id), and job status endpoints."""

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from backend.app.schemas.event import CanonicalEvent
from backend.app.services.datasets import (
    DEFAULT_WORKSPACE,
    cancel_job,
    create_dataset,
    get_dataset,
    get_job,
    list_datasets,
    submit_version_import,
)

router = APIRouter(tags=["Datasets & Jobs"])


class CreateDatasetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)


class VersionImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    events: list[CanonicalEvent] = Field(min_length=1, max_length=1000)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=256)


@router.post("/datasets", status_code=201)
def create_dataset_endpoint(payload: CreateDatasetRequest):
    """Creates a named dataset in the workspace."""
    try:
        return create_dataset(
            name=payload.name,
            description=payload.description,
            workspace_id=DEFAULT_WORKSPACE,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/datasets")
def list_datasets_endpoint():
    """Lists all datasets in the current workspace."""
    return {"workspace_id": DEFAULT_WORKSPACE, "items": list_datasets(DEFAULT_WORKSPACE)}


@router.get("/datasets/{dataset_id}")
def get_dataset_endpoint(dataset_id: str):
    """Retrieves a dataset and all its immutable versions."""
    ds = get_dataset(dataset_id, workspace_id=DEFAULT_WORKSPACE)
    if not ds:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    return ds


@router.post("/datasets/{dataset_id}/versions/imports", status_code=202)
def import_dataset_version_endpoint(
    dataset_id: str,
    payload: VersionImportRequest,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Accepts a bounded event batch + idempotency key and queues an async analysis job (202)."""
    key = idempotency_key_header or payload.idempotency_key
    try:
        return submit_version_import(
            dataset_id=dataset_id,
            events=payload.events,
            idempotency_key=key,
            workspace_id=DEFAULT_WORKSPACE,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/jobs/{job_id}")
def get_job_endpoint(job_id: str):
    """Returns analysis job status, stage, totals, errors, and retry eligibility."""
    job = get_job(job_id, workspace_id=DEFAULT_WORKSPACE)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return job


@router.post("/jobs/{job_id}/cancel")
def cancel_job_endpoint(job_id: str):
    """Cancels a queued or running analysis job."""
    job = cancel_job(job_id, workspace_id=DEFAULT_WORKSPACE)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found")
    return job
