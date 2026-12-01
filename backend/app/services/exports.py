"""Version-pinned report export job service with short-lived download tokens."""

import json
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from backend.app.db.connection import connect
from backend.app.services.auth import hash_token
from backend.app.services.investigations import get_investigation
from backend.app.services.snapshots import get_published_run, read_alerts_snapshot

EXPORT_TOKEN_TTL_SECONDS = 300  # 5 minutes short-lived download link


def create_export_job(
    workspace_id: str,
    user_id: str,
    dataset_version: str | None = None,
    investigation_id: str | None = None,
    alert_id: str | None = None,
    analysis_window: str = "UTC",
    sections: list[str] | None = None,
    export_format: str = "markdown",
) -> dict:
    """Creates a version-pinned report export job and generates a short-lived download link."""
    export_id = uuid4()
    raw_token = f"ss_dl_{secrets.token_urlsafe(24)}"
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=EXPORT_TOKEN_TTL_SECONDS)
    sections = sections or ["summary", "attribution", "cib", "amplifiers", "verdict", "evidence"]

    run = get_published_run(dataset_version, workspace_id=workspace_id)
    alerts_data = read_alerts_snapshot(run) if run else {"alerts": []}
    matched_alert = None
    if alert_id and alerts_data.get("alerts"):
        matched_alert = next((a for a in alerts_data["alerts"] if a.get("alert_id") == alert_id), None)
    if not matched_alert and alerts_data.get("alerts"):
        matched_alert = alerts_data["alerts"][0]

    inv = get_investigation(investigation_id, workspace_id=workspace_id) if investigation_id else None

    topic_label = (
        (inv.get("topic") if inv else None)
        or (matched_alert.get("topic_label") if matched_alert else None)
        or "Workspace Intelligence Scope"
    )
    score = matched_alert.get("attention_score", 0) if matched_alert else 0
    threat = matched_alert.get("threat_level", "LOW") if matched_alert else "LOW"
    vol = matched_alert.get("analyzed_volume", 0) if matched_alert else 0
    verdict = inv.get("verdict", "UNREVIEWED") if inv else "UNREVIEWED"
    notes = inv.get("notes", "") if inv else ""

    lines = [
        f"# SocialScope Intelligence Brief — {topic_label}",
        f"- **Workspace**: `{workspace_id}`",
        f"- **Dataset Version**: `{dataset_version or (run['dataset_version_id'] if run else 'unpinned')}`",
        f"- **Analysis Window**: `{analysis_window}`",
        f"- **Generated At**: `{now.isoformat()}`",
        f"- **Attention Score**: `{score}/100 ({threat})`",
        f"- **Analyst Verdict**: `{verdict}`",
        "",
        "## Executive Summary",
        f"- Analyzed Volume: {vol} events",
        f"- Included Sections: {', '.join(sections)}",
    ]
    if notes:
        lines.extend(["", "## Analyst Notes", notes])
    if matched_alert and matched_alert.get("patient_zero"):
        pz = matched_alert["patient_zero"]
        lines.extend([
            "",
            "## Patient Zero Attribution",
            f"- Actor: `{pz.get('actor_ref', 'anonymous')}`",
            f"- Platform: `{pz.get('platform', 'unknown')}`",
            f"- Timestamp: `{pz.get('timestamp', 'N/A')}`",
        ])

    if export_format == "json":
        file_payload = json.dumps(
            {
                "export_id": str(export_id),
                "workspace_id": workspace_id,
                "dataset_version": dataset_version or (run["dataset_version_id"] if run else None),
                "analysis_window": analysis_window,
                "generated_at": now.isoformat(),
                "topic": topic_label,
                "attention_score": score,
                "threat_level": threat,
                "verdict": verdict,
                "notes": notes,
                "sections": sections,
            },
            indent=2,
        )
    else:
        file_payload = "\n".join(lines)

    with connect() as conn:
        conn.execute(
            """INSERT INTO export_jobs
               (export_id, workspace_id, dataset_version_id, investigation_id, alert_id,
                format, status, download_token_hash, token_expires_at, file_payload, created_by, created_at, completed_at)
               VALUES (%s, %s, %s, %s, %s, %s, 'succeeded', %s, %s, %s, %s, %s, %s)""",
            (
                export_id,
                workspace_id,
                dataset_version or (run["dataset_version_id"] if run else None),
                investigation_id,
                alert_id,
                export_format,
                hash_token(raw_token),
                expires_at,
                file_payload,
                user_id,
                now,
                now,
            ),
        )

    return {
        "export_id": str(export_id),
        "workspace_id": workspace_id,
        "dataset_version": dataset_version or (run["dataset_version_id"] if run else None),
        "analysis_window": analysis_window,
        "status": "succeeded",
        "format": export_format,
        "download_url": f"/v1/workspaces/{workspace_id}/reports/{export_id}/download?token={raw_token}",
        "download_token_expires_at": expires_at.isoformat(),
        "created_at": now.isoformat(),
        "summary": {
            "topic": topic_label,
            "attention_score": score,
            "threat_level": threat,
            "analyst_verdict": verdict,
            "included_events_count": vol,
        },
        "markdown": file_payload if export_format == "markdown" else None,
    }


def get_export_job(workspace_id: str, export_id: str) -> dict | None:
    try:
        parsed = UUID(export_id)
    except ValueError:
        return None
    with connect() as conn:
        row = conn.execute(
            """SELECT export_id, workspace_id, dataset_version_id, investigation_id, alert_id,
                      format, status, token_expires_at, created_at, completed_at
               FROM export_jobs WHERE export_id = %s AND workspace_id = %s""",
            (parsed, workspace_id),
        ).fetchone()
    if not row:
        return None
    return {
        "export_id": str(row["export_id"]),
        "workspace_id": row["workspace_id"],
        "dataset_version": row["dataset_version_id"],
        "investigation_id": row["investigation_id"],
        "alert_id": row["alert_id"],
        "format": row["format"],
        "status": row["status"],
        "download_token_expires_at": row["token_expires_at"].isoformat(),
        "created_at": row["created_at"].isoformat(),
        "completed_at": row["completed_at"].isoformat() if row["completed_at"] else None,
    }


def download_export(workspace_id: str, export_id: str, raw_token: str) -> dict:
    """Verifies export belongs to workspace and short-lived token is valid & unexpired."""
    try:
        parsed = UUID(export_id)
    except ValueError as exc:
        raise KeyError("Export not found") from exc

    now = datetime.now(timezone.utc)
    with connect() as conn:
        row = conn.execute(
            """SELECT export_id, workspace_id, format, download_token_hash, token_expires_at, file_payload
               FROM export_jobs WHERE export_id = %s AND workspace_id = %s""",
            (parsed, workspace_id),
        ).fetchone()
    if not row:
        raise KeyError("Export not found in workspace")
    if not raw_token or hash_token(raw_token) != row["download_token_hash"]:
        raise PermissionError("Invalid download token")
    if row["token_expires_at"] <= now:
        raise PermissionError("Download link has expired")
    return {
        "export_id": str(row["export_id"]),
        "format": row["format"],
        "content": row["file_payload"],
    }
