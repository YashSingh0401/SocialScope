"""Persistent investigation services with workspace scoping and optimistic concurrency control."""

import os
from datetime import datetime, timezone
from backend.app.db.connection import connect

# In-memory store fallback when PostgreSQL is not configured (demo mode)
_fallback_investigations: dict[tuple[str, str], dict] = {}


def list_investigations(workspace_id: str = "default-workspace") -> list[dict]:
    """Returns stored analyst investigations scoped to workspace_id."""
    has_db = bool(os.environ.get("DATABASE_URL"))
    if has_db:
        try:
            with connect() as conn:
                rows = conn.execute(
                    """SELECT investigation_id, workspace_id, alert_id, topic, verdict, analyst, notes,
                              revision, created_at, updated_at
                       FROM investigations
                       WHERE workspace_id = %s
                       ORDER BY updated_at DESC""",
                    (workspace_id,),
                ).fetchall()
                return [
                    {
                        "id": r["investigation_id"],
                        "investigation_id": r["investigation_id"],
                        "workspace_id": r["workspace_id"],
                        "alert_id": r["alert_id"],
                        "topic": r["topic"],
                        "verdict": r["verdict"],
                        "analyst": r["analyst"],
                        "notes": r["notes"],
                        "revision": r["revision"],
                        "timestamp": r["updated_at"].isoformat() if hasattr(r["updated_at"], "isoformat") else str(r["updated_at"]),
                        "created_at": r["created_at"].isoformat() if hasattr(r["created_at"], "isoformat") else str(r["created_at"]),
                    }
                    for r in rows
                ]
        except Exception:
            pass

    items = [v for (wid, _), v in _fallback_investigations.items() if wid == workspace_id]
    return sorted(items, key=lambda x: x.get("timestamp", ""), reverse=True)


def get_investigation(investigation_id: str, workspace_id: str = "default-workspace") -> dict | None:
    """Retrieves an investigation scoped to workspace_id. Returns None if not found."""
    has_db = bool(os.environ.get("DATABASE_URL"))
    if has_db:
        try:
            with connect() as conn:
                row = conn.execute(
                    """SELECT investigation_id, workspace_id, alert_id, topic, verdict, analyst, notes,
                              revision, created_at, updated_at
                       FROM investigations
                       WHERE investigation_id = %s AND workspace_id = %s""",
                    (investigation_id, workspace_id),
                ).fetchone()
                if not row:
                    return None
                decisions = conn.execute(
                    """SELECT decision, note, analyst, revision, recorded_at
                       FROM investigation_decisions
                       WHERE investigation_id = %s
                       ORDER BY revision DESC""",
                    (investigation_id,),
                ).fetchall()
                return {
                    "id": row["investigation_id"],
                    "investigation_id": row["investigation_id"],
                    "workspace_id": row["workspace_id"],
                    "alert_id": row["alert_id"],
                    "topic": row["topic"],
                    "verdict": row["verdict"],
                    "analyst": row["analyst"],
                    "notes": row["notes"],
                    "revision": row["revision"],
                    "version": row["revision"],
                    "timestamp": row["updated_at"].isoformat() if hasattr(row["updated_at"], "isoformat") else str(row["updated_at"]),
                    "created_at": row["created_at"].isoformat() if hasattr(row["created_at"], "isoformat") else str(row["created_at"]),
                    "audit_history": [
                        {
                            "decision": d["decision"],
                            "note": d["note"],
                            "analyst": d["analyst"],
                            "revision": d["revision"],
                            "timestamp": d["recorded_at"].isoformat() if hasattr(d["recorded_at"], "isoformat") else str(d["recorded_at"]),
                        }
                        for d in decisions
                    ],
                }
        except Exception:
            pass

    return _fallback_investigations.get((workspace_id, investigation_id))


def create_or_update_investigation(payload: dict, workspace_id: str = "default-workspace") -> dict:
    """Creates or updates an investigation record scoped to workspace_id."""
    inv_id = payload.get("id") or payload.get("investigation_id")
    if not inv_id:
        count = len(_fallback_investigations) + 1
        inv_id = f"inv_{count}"

    alert_id = payload.get("alert_id", "general")
    topic = payload.get("topic", "General Scope")
    verdict = payload.get("verdict", "INVESTIGATING")
    analyst = payload.get("analyst", "Lead Analyst")
    notes = payload.get("notes", "")
    now = datetime.now(timezone.utc)

    has_db = bool(os.environ.get("DATABASE_URL"))
    if has_db:
        try:
            with connect() as conn:
                existing = conn.execute(
                    "SELECT workspace_id FROM investigations WHERE investigation_id = %s",
                    (inv_id,),
                ).fetchone()
                if existing and existing["workspace_id"] != workspace_id:
                    raise PermissionError("Investigation belongs to another workspace")

                row = conn.execute(
                    """INSERT INTO investigations
                       (investigation_id, workspace_id, alert_id, topic, verdict, analyst, notes, revision, created_at, updated_at)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, 1, %s, %s)
                       ON CONFLICT (investigation_id) DO UPDATE SET
                           verdict = EXCLUDED.verdict,
                           analyst = EXCLUDED.analyst,
                           notes = EXCLUDED.notes,
                           revision = investigations.revision + 1,
                           updated_at = EXCLUDED.updated_at
                       RETURNING investigation_id, workspace_id, alert_id, topic, verdict, analyst, notes, revision, updated_at""",
                    (inv_id, workspace_id, alert_id, topic, verdict, analyst, notes, now, now),
                ).fetchone()
                return {
                    "id": row["investigation_id"],
                    "investigation_id": row["investigation_id"],
                    "workspace_id": row["workspace_id"],
                    "alert_id": row["alert_id"],
                    "topic": row["topic"],
                    "verdict": row["verdict"],
                    "analyst": row["analyst"],
                    "notes": row["notes"],
                    "revision": row["revision"],
                    "version": row["revision"],
                    "timestamp": row["updated_at"].isoformat(),
                }
        except PermissionError:
            raise
        except Exception:
            pass

    existing = _fallback_investigations.get((workspace_id, inv_id))
    rev = (existing.get("revision", 1) + 1) if existing else 1
    entry = {
        "id": inv_id,
        "investigation_id": inv_id,
        "workspace_id": workspace_id,
        "alert_id": alert_id,
        "topic": topic,
        "verdict": verdict,
        "analyst": analyst,
        "notes": notes,
        "revision": rev,
        "version": rev,
        "timestamp": now.isoformat(),
    }
    _fallback_investigations[(workspace_id, inv_id)] = entry
    return entry


def record_investigation_decision(
    investigation_id: str,
    decision: str,
    note: str,
    expected_revision: int,
    analyst: str = "Lead Analyst",
    workspace_id: str = "default-workspace",
) -> dict:
    """Records an analyst decision with optimistic locking against expected_revision.

    Raises:
        KeyError: if investigation does not exist in workspace (HTTP 404).
        ValueError: if expected_revision != current revision (HTTP 409 stale edit conflict).
    """
    has_db = bool(os.environ.get("DATABASE_URL"))
    now = datetime.now(timezone.utc)

    if has_db:
        try:
            with connect() as conn:
                row = conn.execute(
                    """SELECT investigation_id, revision, alert_id, topic, verdict, analyst, notes
                       FROM investigations
                       WHERE investigation_id = %s AND workspace_id = %s
                       FOR UPDATE""",
                    (investigation_id, workspace_id),
                ).fetchone()
                if not row:
                    raise KeyError(f"Investigation {investigation_id} not found")

                current_rev = row["revision"]
                if current_rev != expected_revision:
                    raise ValueError(
                        f"Stale edit conflict: expected revision {expected_revision}, but current revision is {current_rev}"
                    )

                next_rev = current_rev + 1
                conn.execute(
                    """UPDATE investigations
                       SET verdict = %s, notes = %s, analyst = %s, revision = %s, updated_at = %s
                       WHERE investigation_id = %s AND workspace_id = %s""",
                    (decision, note, analyst, next_rev, now, investigation_id, workspace_id),
                )
                conn.execute(
                    """INSERT INTO investigation_decisions (investigation_id, decision, note, analyst, revision, recorded_at)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (investigation_id, decision, note, analyst, next_rev, now),
                )

                return {
                    "investigation_id": investigation_id,
                    "workspace_id": workspace_id,
                    "decision": decision,
                    "note": note,
                    "analyst": analyst,
                    "revision": next_rev,
                    "updated_at": now.isoformat(),
                }
        except (KeyError, ValueError):
            raise
        except Exception:
            pass

    if (workspace_id, investigation_id) not in _fallback_investigations:
        raise KeyError(f"Investigation {investigation_id} not found")

    item = _fallback_investigations[(workspace_id, investigation_id)]
    current_rev = item.get("revision", 1)
    if current_rev != expected_revision:
        raise ValueError(
            f"Stale edit conflict: expected revision {expected_revision}, but current revision is {current_rev}"
        )

    next_rev = current_rev + 1
    item["verdict"] = decision
    item["notes"] = note
    item["analyst"] = analyst
    item["revision"] = next_rev
    item["version"] = next_rev
    item["timestamp"] = now.isoformat()

    return {
        "investigation_id": investigation_id,
        "workspace_id": workspace_id,
        "decision": decision,
        "note": note,
        "analyst": analyst,
        "revision": next_rev,
        "updated_at": now.isoformat(),
    }
