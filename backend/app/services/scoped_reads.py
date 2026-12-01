"""Workspace- and version-scoped read queries with cursor pagination and explicit coverage gaps."""

import base64
from datetime import datetime, timezone
from uuid import UUID

from backend.app.db.connection import connect
from backend.app.services.platform_analytics import _aggregate_platform_events
from ml.sentiment.registry import PIPELINE_VERSION


def _encode_cursor(ts: datetime, event_id: UUID) -> str:
    raw = f"{ts.astimezone(timezone.utc).isoformat()}|{event_id}"
    return base64.urlsafe_b64encode(raw.encode("utf-8")).decode("ascii")


def _decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        ts_str, id_str = raw.split("|", 1)
        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return ts.astimezone(timezone.utc), UUID(id_str)
    except Exception as exc:
        raise ValueError("Invalid pagination cursor") from exc


def _verify_version_belongs_to_workspace(conn, workspace_id: str, dataset_version: str) -> bool:
    if dataset_version == "live-stream":
        return True
    row = conn.execute(
        """SELECT dv.version_id
           FROM dataset_versions dv
           JOIN datasets d ON d.dataset_id = dv.dataset_id
           WHERE dv.version_id = %s AND d.workspace_id = %s""",
        (dataset_version, workspace_id),
    ).fetchone()
    return bool(row)


def _version_base_where(
    workspace_id: str,
    dataset_version: str,
    since: datetime | None,
    until: datetime | None,
    platform: str | None = None,
    language: str | None = None,
    sentiment: str | None = None,
) -> tuple[str, str, list]:
    """Builds parameterized FROM/JOIN and WHERE clauses strictly scoped to workspace + dataset_version."""
    if dataset_version == "live-stream":
        from_clause = (
            " FROM events e"
            " LEFT JOIN event_annotations a ON a.event_id = e.event_id AND a.pipeline_version = %s"
        )
        args: list = [PIPELINE_VERSION]
        clauses: list[str] = []
        # Only include events that belong to datasets in this workspace OR unassociated legacy events if default-workspace
        if workspace_id == "default-workspace":
            clauses.append(
                "(NOT EXISTS (SELECT 1 FROM dataset_events de JOIN dataset_versions dv ON dv.version_id = de.version_id "
                "JOIN datasets d ON d.dataset_id = dv.dataset_id WHERE de.event_id = e.event_id AND d.workspace_id <> %s))"
            )
            args.append(workspace_id)
        else:
            clauses.append(
                "EXISTS (SELECT 1 FROM dataset_events de JOIN dataset_versions dv ON dv.version_id = de.version_id "
                "JOIN datasets d ON d.dataset_id = dv.dataset_id WHERE de.event_id = e.event_id AND d.workspace_id = %s)"
            )
            args.append(workspace_id)
    else:
        from_clause = (
            " FROM dataset_events de"
            " JOIN dataset_versions dv ON dv.version_id = de.version_id"
            " JOIN datasets d ON d.dataset_id = dv.dataset_id"
            " JOIN events e ON e.event_id = de.event_id"
            " LEFT JOIN event_annotations a ON a.event_id = e.event_id AND a.pipeline_version = %s"
        )
        args = [PIPELINE_VERSION]
        clauses = ["d.workspace_id = %s", "de.version_id = %s"]
        args.extend([workspace_id, dataset_version])

    if since is not None:
        clauses.append("e.timestamp >= %s")
        args.append(since.astimezone(timezone.utc))
    if until is not None:
        clauses.append("e.timestamp < %s")
        args.append(until.astimezone(timezone.utc))
    if platform:
        clauses.append("lower(e.platform) = %s")
        args.append(platform.lower().strip())
    if language and language != "all":
        clauses.append("a.result->>'language' = %s")
        args.append(language)
    if sentiment:
        clauses.append("a.result->>'sentiment' = %s")
        args.append(sentiment)

    where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return from_clause, where_sql, args


def get_scoped_overview(
    workspace_id: str,
    dataset_version: str,
    since: datetime | None = None,
    until: datetime | None = None,
    platform: str | None = None,
    language: str | None = None,
    sentiment: str | None = None,
) -> dict:
    with connect() as conn:
        if not _verify_version_belongs_to_workspace(conn, workspace_id, dataset_version):
            raise KeyError(f"Dataset version '{dataset_version}' not found in workspace '{workspace_id}'")

        from_sql, where_sql, args = _version_base_where(
            workspace_id, dataset_version, since, until, platform, language, sentiment
        )

        counts = conn.execute(
            "SELECT count(*) AS eligible_count, "
            "count(a.event_id) AS annotated_count, "
            "count(*) FILTER (WHERE a.result->>'sentiment_status' = 'predicted') AS sentiment_available, "
            "count(*) FILTER (WHERE a.result->>'sentiment_status' = 'unavailable') AS sentiment_unavailable, "
            "count(*) FILTER (WHERE e.actor_ref IS NULL) AS missing_actor_count"
            + from_sql + where_sql,
            args,
        ).fetchone()

        sentiment_rows = conn.execute(
            "SELECT coalesce(a.result->>'sentiment', 'unavailable') AS label, count(*) AS count"
            + from_sql + where_sql + " GROUP BY 1 ORDER BY 1",
            args,
        ).fetchall()

        languages = conn.execute(
            "SELECT coalesce(a.result->>'language', 'pending') AS label, count(*) AS count"
            + from_sql + where_sql + " GROUP BY 1 ORDER BY 2 DESC",
            args,
        ).fetchall()

        timeline = conn.execute(
            "SELECT date_trunc('day', e.timestamp AT TIME ZONE 'UTC') AS day, count(*) AS count"
            + from_sql + where_sql + " GROUP BY 1 ORDER BY 1",
            args,
        ).fetchall()

        platforms = conn.execute(
            "SELECT lower(e.platform) AS platform, count(*) AS count, max(e.timestamp) AS latest_time"
            + from_sql + where_sql + " GROUP BY 1 ORDER BY 2 DESC",
            args,
        ).fetchall()

    eligible = int(counts["eligible_count"])
    annotated = int(counts["annotated_count"])
    sent_avail = int(counts["sentiment_available"])
    sent_unavail = int(counts["sentiment_unavailable"])
    pending = max(0, eligible - annotated)

    gaps = []
    if pending > 0:
        gaps.append({"kind": "pending_annotation", "count": pending, "detail": f"{pending} of {eligible} eligible events awaiting NLP annotation"})
    if sent_unavail > 0:
        gaps.append({"kind": "unavailable_sentiment", "count": sent_unavail, "detail": f"{sent_unavail} events have unsupported/undetermined sentiment"})
    if counts["missing_actor_count"] > 0:
        gaps.append({"kind": "missing_actor_ref", "count": int(counts["missing_actor_count"]), "detail": "Some records omit actor_ref"})

    return {
        "workspace_id": workspace_id,
        "dataset_version": dataset_version,
        "total": eligible,
        "eligible_count": eligible,
        "annotated_count": annotated,
        "sentiment_available": sent_avail,
        "sentiment_unavailable": sent_unavail,
        "sentiment": sentiment_rows,
        "languages": languages,
        "platforms": [
            {
                "platform": p["platform"],
                "count": int(p["count"]),
                "latest_time": p["latest_time"].isoformat() if p["latest_time"] else None,
            }
            for p in platforms
        ],
        "timeline": [
            {
                "day": str(t["day"])[:10],
                "count": int(t["count"]),
            }
            for t in timeline
        ],
        "gaps": gaps,
        "unavailable_metrics": ["views"] if eligible == 0 else [],
        "pipeline_version": PIPELINE_VERSION,
    }


def get_scoped_evidence(
    workspace_id: str,
    dataset_version: str,
    since: datetime | None = None,
    until: datetime | None = None,
    platform: str | None = None,
    language: str | None = None,
    sentiment: str | None = None,
    cursor: str | None = None,
    limit: int = 25,
) -> dict:
    with connect() as conn:
        if not _verify_version_belongs_to_workspace(conn, workspace_id, dataset_version):
            raise KeyError(f"Dataset version '{dataset_version}' not found in workspace '{workspace_id}'")

        from_sql, where_sql, args = _version_base_where(
            workspace_id, dataset_version, since, until, platform, language, sentiment
        )

        counts = conn.execute(
            "SELECT count(*) AS eligible_count, count(a.event_id) AS annotated_count"
            + from_sql + where_sql,
            args,
        ).fetchone()

        cursor_clause = ""
        cursor_args = list(args)
        if cursor:
            c_ts, c_id = _decode_cursor(cursor)
            prefix = " AND " if where_sql else " WHERE "
            cursor_clause = f"{prefix}(e.timestamp, e.event_id) < (%s, %s)"
            cursor_args.extend([c_ts, c_id])

        rows = conn.execute(
            "SELECT e.event_id, e.platform, e.source_id, e.actor_ref, e.timestamp, e.text, e.language AS supplied_language, "
            "e.payload, a.result AS analysis"
            + from_sql + where_sql + cursor_clause
            + " ORDER BY e.timestamp DESC, e.event_id DESC LIMIT %s",
            [*cursor_args, limit + 1],
        ).fetchall()

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_cursor = None
    if has_more and page_rows:
        last = page_rows[-1]
        next_cursor = _encode_cursor(last["timestamp"], last["event_id"])

    items = []
    for r in page_rows:
        analysis = r["analysis"] or {}
        items.append({
            "event_id": str(r["event_id"]),
            "platform": r["platform"],
            "source_id": r["source_id"],
            "actor_ref": r["actor_ref"],
            "actor_missing": r["actor_ref"] is None,
            "timestamp": r["timestamp"].isoformat(),
            "text": r["text"],
            "supplied_language": r["supplied_language"],
            "detected_language": analysis.get("language", "pending"),
            "sentiment": analysis.get("sentiment", "unavailable"),
            "sentiment_status": analysis.get("sentiment_status", "pending"),
            "emotion": analysis.get("emotion"),
            "hashtags": (r["payload"] or {}).get("hashtags", []),
            "engagement": (r["payload"] or {}).get("engagement", {}),
            "interactions": (r["payload"] or {}).get("interactions", []),
        })

    return {
        "workspace_id": workspace_id,
        "dataset_version": dataset_version,
        "items": items,
        "eligible_count": int(counts["eligible_count"]),
        "annotated_count": int(counts["annotated_count"]),
        "limit": limit,
        "next_cursor": next_cursor,
        "has_more": has_more,
    }


def get_scoped_platform_analysis(
    workspace_id: str,
    platform: str,
    dataset_version: str,
    since: datetime | None = None,
    until: datetime | None = None,
) -> dict:
    p = platform.lower().strip()
    if p == "twitter":
        p = "x"
    with connect() as conn:
        if not _verify_version_belongs_to_workspace(conn, workspace_id, dataset_version):
            raise KeyError(f"Dataset version '{dataset_version}' not found in workspace '{workspace_id}'")

        # Handle both 'x' and 'twitter' if requested for X
        plat_filter = p
        from_sql, where_sql, args = _version_base_where(
            workspace_id, dataset_version, since, until, platform=plat_filter
        )
        rows = conn.execute(
            "SELECT e.event_id, e.platform, e.source_id, e.actor_ref, e.timestamp, e.text, e.payload, a.result AS analysis"
            + from_sql + where_sql + " ORDER BY e.timestamp DESC LIMIT 300",
            args,
        ).fetchall()

    if not rows:
        return {
            "workspace_id": workspace_id,
            "dataset_version": dataset_version,
            "platform": p,
            "is_live_data": True,
            "eligible_count": 0,
            "annotated_count": 0,
            "metrics": {},
            "timeline": [],
            "evidence_list": [],
            "gaps": [{"kind": "empty_platform_slice", "count": 0, "detail": f"No {p} records in selected window"}],
        }

    aggregated = _aggregate_platform_events(p, rows)
    annotated = sum(1 for r in rows if r.get("analysis"))
    aggregated["workspace_id"] = workspace_id
    aggregated["dataset_version"] = dataset_version
    aggregated["eligible_count"] = len(rows)
    aggregated["annotated_count"] = annotated
    aggregated["gaps"] = (
        [{"kind": "pending_annotation", "count": len(rows) - annotated, "detail": "Pending NLP enrichment"}]
        if annotated < len(rows)
        else []
    )
    return aggregated
