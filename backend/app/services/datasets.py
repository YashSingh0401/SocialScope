"""Dataset versioning and durable import job queue service."""

import hashlib
import json
import os
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from psycopg.types.json import Jsonb

from backend.app.db.connection import connect
from backend.app.schemas.event import CanonicalEvent

DEFAULT_WORKSPACE = os.environ.get("WORKSPACE_ID", "default-workspace")


def compute_payload_digest(events: list[CanonicalEvent]) -> str:
    """Produces a deterministic SHA-256 digest of the canonical event batch."""
    serialized = json.dumps(
        [e.model_dump(mode="json") for e in events],
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def create_dataset(name: str, description: str = "", workspace_id: str = DEFAULT_WORKSPACE) -> dict:
    """Creates a named dataset scoped to a workspace."""
    dataset_id = f"ds_{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc)
    with connect() as conn:
        existing = conn.execute(
            "SELECT dataset_id FROM datasets WHERE workspace_id = %s AND name = %s",
            (workspace_id, name),
        ).fetchone()
        if existing:
            raise ValueError(f"Dataset '{name}' already exists in workspace '{workspace_id}'")

        conn.execute(
            """INSERT INTO datasets (dataset_id, workspace_id, name, description, created_at)
               VALUES (%s, %s, %s, %s, %s)""",
            (dataset_id, workspace_id, name, description, now),
        )
    return {
        "dataset_id": dataset_id,
        "workspace_id": workspace_id,
        "name": name,
        "description": description,
        "active_version_id": None,
        "created_at": now.isoformat(),
    }


def list_datasets(workspace_id: str = DEFAULT_WORKSPACE) -> list[dict]:
    """Lists all datasets in a workspace along with version counts."""
    with connect() as conn:
        rows = conn.execute(
            """SELECT d.dataset_id, d.workspace_id, d.name, d.description,
                      d.active_version_id, d.created_at,
                      count(v.version_id) AS version_count
               FROM datasets d
               LEFT JOIN dataset_versions v ON v.dataset_id = d.dataset_id
               WHERE d.workspace_id = %s
               GROUP BY d.dataset_id, d.workspace_id, d.name, d.description, d.active_version_id, d.created_at
               ORDER BY d.created_at DESC""",
            (workspace_id,),
        ).fetchall()
    return [
        {
            "dataset_id": r["dataset_id"],
            "workspace_id": r["workspace_id"],
            "name": r["name"],
            "description": r["description"],
            "active_version_id": r["active_version_id"],
            "version_count": r["version_count"],
            "created_at": r["created_at"].isoformat(),
        }
        for r in rows
    ]


def get_dataset(dataset_id: str, workspace_id: str = DEFAULT_WORKSPACE) -> dict | None:
    """Retrieves a dataset and its versions. Returns None if not found."""
    with connect() as conn:
        ds = conn.execute(
            """SELECT dataset_id, workspace_id, name, description, active_version_id, created_at
               FROM datasets WHERE dataset_id = %s AND workspace_id = %s""",
            (dataset_id, workspace_id),
        ).fetchone()
        if not ds:
            return None

        versions = conn.execute(
            """SELECT version_id, version_number, status, event_count, created_at, published_at
               FROM dataset_versions WHERE dataset_id = %s ORDER BY version_number DESC""",
            (dataset_id,),
        ).fetchall()

    return {
        "dataset_id": ds["dataset_id"],
        "workspace_id": ds["workspace_id"],
        "name": ds["name"],
        "description": ds["description"],
        "active_version_id": ds["active_version_id"],
        "created_at": ds["created_at"].isoformat(),
        "versions": [
            {
                "version_id": v["version_id"],
                "version_number": v["version_number"],
                "status": v["status"],
                "event_count": v["event_count"],
                "created_at": v["created_at"].isoformat(),
                "published_at": v["published_at"].isoformat() if v["published_at"] else None,
            }
            for v in versions
        ],
    }


def submit_version_import(
    dataset_id: str,
    events: list[CanonicalEvent],
    idempotency_key: str | None = None,
    workspace_id: str = DEFAULT_WORKSPACE,
) -> dict:
    """Creates an immutable dataset version and queues an asynchronous analysis job.

    Raises:
        KeyError: if dataset_id does not exist in workspace_id (HTTP 404).
        ValueError: if idempotency_key is reused with a different payload digest (HTTP 409).
    """
    payload_digest = compute_payload_digest(events)
    now = datetime.now(timezone.utc)

    with connect() as conn:
        ds = conn.execute(
            "SELECT dataset_id, name FROM datasets WHERE dataset_id = %s AND workspace_id = %s",
            (dataset_id, workspace_id),
        ).fetchone()
        if not ds:
            raise KeyError(f"Dataset '{dataset_id}' not found in workspace '{workspace_id}'")

        if idempotency_key:
            existing_job = conn.execute(
                """SELECT job_id, dataset_id, version_id, payload_digest, status, stage
                   FROM analysis_jobs
                   WHERE workspace_id = %s AND idempotency_key = %s""",
                (workspace_id, idempotency_key),
            ).fetchone()
            if existing_job:
                if existing_job["payload_digest"] != payload_digest:
                    raise ValueError(
                        "Idempotency-Key reused with modified payload digest"
                    )
                return {
                    "job_id": str(existing_job["job_id"]),
                    "dataset_id": existing_job["dataset_id"],
                    "version_id": existing_job["version_id"],
                    "status": existing_job["status"],
                    "stage": existing_job["stage"],
                    "idempotent_replay": True,
                }

        max_ver_row = conn.execute(
            "SELECT coalesce(max(version_number), 0) AS max_ver FROM dataset_versions WHERE dataset_id = %s",
            (dataset_id,),
        ).fetchone()
        next_ver = int(max_ver_row["max_ver"]) + 1
        version_id = f"{dataset_id}_v{next_ver}"

        conn.execute(
            """INSERT INTO dataset_versions (version_id, dataset_id, version_number, status, event_count, created_at)
               VALUES (%s, %s, %s, 'queued', %s, %s)""",
            (version_id, dataset_id, next_ver, len(events), now),
        )

        # Persist canonical events and link them to this immutable version
        run_id = uuid4()
        inserted = duplicates = conflicts = 0
        event_ids: list[UUID] = []

        for event in events:
            payload = event.model_dump(mode="json")
            identity = json.dumps([event.platform, event.source_id], ensure_ascii=False)
            event_id = uuid5(NAMESPACE_URL, "socialscope:" + identity)
            row = conn.execute(
                """INSERT INTO events
                   (event_id, platform, source_id, actor_ref, timestamp, text, language, payload)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (platform, source_id) DO NOTHING RETURNING event_id""",
                (
                    event_id,
                    event.platform,
                    event.source_id,
                    event.actor_ref,
                    event.timestamp,
                    event.text,
                    event.language,
                    Jsonb(payload),
                ),
            ).fetchone()
            if row:
                inserted += 1
            else:
                existing = conn.execute(
                    "SELECT payload FROM events WHERE platform=%s AND source_id=%s",
                    (event.platform, event.source_id),
                ).fetchone()
                if existing and existing["payload"] == payload:
                    duplicates += 1
                else:
                    conflicts += 1

            event_ids.append(event_id)
            conn.execute(
                """INSERT INTO dataset_events (version_id, event_id)
                   VALUES (%s, %s) ON CONFLICT DO NOTHING""",
                (version_id, event_id),
            )

        conn.execute(
            """INSERT INTO import_runs (run_id, dataset_name, received, inserted, duplicates, conflicts)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (run_id, f"{ds['name']}:v{next_ver}", len(events), inserted, duplicates, conflicts),
        )
        for eid in set(event_ids):
            conn.execute(
                "INSERT INTO import_events (run_id, event_id) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (run_id, eid),
            )

        job_id = uuid4()
        conn.execute(
            """INSERT INTO analysis_jobs
               (job_id, workspace_id, dataset_id, version_id, idempotency_key, payload_digest,
                status, stage, total_events, processed_events, created_at, updated_at)
               VALUES (%s, %s, %s, %s, %s, %s, 'queued', 'queued', %s, 0, %s, %s)""",
            (
                job_id,
                workspace_id,
                dataset_id,
                version_id,
                idempotency_key,
                payload_digest,
                len(events),
                now,
                now,
            ),
        )

    return {
        "job_id": str(job_id),
        "dataset_id": dataset_id,
        "version_id": version_id,
        "status": "queued",
        "stage": "queued",
        "idempotent_replay": False,
    }


def get_job(job_id: str, workspace_id: str = DEFAULT_WORKSPACE) -> dict | None:
    """Returns job status, current stage, totals, errors, and retry eligibility."""
    try:
        parsed_id = UUID(job_id)
    except ValueError:
        return None

    with connect() as conn:
        row = conn.execute(
            """SELECT job_id, workspace_id, dataset_id, version_id, status, stage,
                      total_events, processed_events, errors, retry_eligible,
                      lease_owner, lease_expires_at, created_at, updated_at, completed_at
               FROM analysis_jobs
               WHERE job_id = %s AND workspace_id = %s""",
            (parsed_id, workspace_id),
        ).fetchone()

    if not row:
        return None

    return {
        "job_id": str(row["job_id"]),
        "workspace_id": row["workspace_id"],
        "dataset_id": row["dataset_id"],
        "version_id": row["version_id"],
        "status": row["status"],
        "stage": row["stage"],
        "totals": {
            "total_events": row["total_events"],
            "processed_events": row["processed_events"],
        },
        "errors": row["errors"],
        "retry_eligible": row["retry_eligible"],
        "lease_expires_at": row["lease_expires_at"].isoformat() if row["lease_expires_at"] else None,
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
        "completed_at": row["completed_at"].isoformat() if row["completed_at"] else None,
    }


def cancel_job(job_id: str, workspace_id: str = DEFAULT_WORKSPACE) -> dict | None:
    """Marks a queued or running job as cancelled."""
    try:
        parsed_id = UUID(job_id)
    except ValueError:
        return None

    now = datetime.now(timezone.utc)
    with connect() as conn:
        row = conn.execute(
            """UPDATE analysis_jobs
               SET status = 'cancelled', stage = 'cancelled', lease_owner = NULL,
                   lease_expires_at = NULL, updated_at = %s, completed_at = %s
               WHERE job_id = %s AND workspace_id = %s AND status IN ('queued', 'running')
               RETURNING job_id, version_id""",
            (now, now, parsed_id, workspace_id),
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE dataset_versions SET status = 'cancelled' WHERE version_id = %s",
                (row["version_id"],),
            )
            return get_job(job_id, workspace_id)

    return get_job(job_id, workspace_id)
