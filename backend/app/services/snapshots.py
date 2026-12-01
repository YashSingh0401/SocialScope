"""Read-side service for serving pre-computed, version-pinned model_run snapshots."""

import os
from backend.app.db.connection import connect

DEFAULT_WORKSPACE = os.environ.get("WORKSPACE_ID", "default-workspace")


def get_published_run(
    dataset_version: str | None = None,
    workspace_id: str = DEFAULT_WORKSPACE,
) -> dict | None:
    """Fetches the latest published model_run, optionally pinned to a dataset_version."""
    if not os.environ.get("DATABASE_URL"):
        return None
    try:
        with connect() as conn:
            if dataset_version:
                row = conn.execute(
                    """SELECT run_id, workspace_id, dataset_version_id, model_version,
                              algorithm_version, input_snapshot, parameters, published_at
                       FROM model_runs
                       WHERE workspace_id = %s AND dataset_version_id = %s AND status = 'published'
                       ORDER BY published_at DESC LIMIT 1""",
                    (workspace_id, dataset_version),
                ).fetchone()
            else:
                row = conn.execute(
                    """SELECT run_id, workspace_id, dataset_version_id, model_version,
                              algorithm_version, input_snapshot, parameters, published_at
                       FROM model_runs
                       WHERE workspace_id = %s AND status = 'published'
                       ORDER BY published_at DESC LIMIT 1""",
                    (workspace_id,),
                ).fetchone()
            return dict(row) if row else None
    except Exception:
        return None


def _run_metadata(run: dict) -> dict:
    return {
        "run_id": str(run["run_id"]),
        "dataset_version": run["dataset_version_id"],
        "model_version": run["model_version"],
        "algorithm_version": run["algorithm_version"],
        "published_at": run["published_at"].isoformat() if run.get("published_at") else None,
        "served_from": "snapshot",
    }


def read_topics_snapshot(run: dict) -> dict:
    with connect() as conn:
        rows = conn.execute(
            """SELECT topic_id, label, keywords, size, exemplar_text, exemplar_id
               FROM topic_snapshots
               WHERE run_id = %s
               ORDER BY size DESC""",
            (run["run_id"],),
        ).fetchall()

    total_events = (run.get("input_snapshot") or {}).get("event_count", 0)
    clustered_count = sum(r["size"] for r in rows)
    return {
        "topics": [
            {
                "topic_id": r["topic_id"],
                "label": r["label"],
                "keywords": r["keywords"],
                "size": r["size"],
                "exemplar_text": r["exemplar_text"],
                "exemplar_id": r["exemplar_id"],
            }
            for r in rows
        ],
        "total_events": total_events,
        "noise_count": max(0, total_events - clustered_count),
        **_run_metadata(run),
    }


def read_trends_snapshot(run: dict) -> dict:
    with connect() as conn:
        rows = conn.execute(
            """SELECT day, volume_now, volume_baseline, growth_rate, is_spike
               FROM trend_snapshots
               WHERE run_id = %s
               ORDER BY day ASC""",
            (run["run_id"],),
        ).fetchall()

    timeline = [
        {
            "day": r["day"],
            "volume_now": r["volume_now"],
            "volume_baseline": r["volume_baseline"],
            "growth_rate": r["growth_rate"],
            "is_spike": r["is_spike"],
        }
        for r in rows
    ]
    spikes = [b for b in timeline if b["is_spike"]]
    return {
        "timeline": timeline,
        "has_active_spike": len(spikes) > 0,
        "spike_alerts": spikes,
        **_run_metadata(run),
    }


def read_network_snapshot(run: dict) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            """SELECT elements, metrics, explicit_edges_count, inferred_edges_count, missing_actors_count
               FROM graph_snapshots
               WHERE run_id = %s""",
            (run["run_id"],),
        ).fetchone()

    if not row:
        return None
    return {
        "elements": row["elements"],
        "metrics": row["metrics"],
        "explicit_edges_count": row["explicit_edges_count"],
        "inferred_edges_count": row["inferred_edges_count"],
        "missing_actors_count": row["missing_actors_count"],
        **_run_metadata(run),
    }


def read_alerts_snapshot(run: dict) -> dict:
    with connect() as conn:
        rows = conn.execute(
            """SELECT dossier
               FROM alert_snapshots
               WHERE run_id = %s
               ORDER BY attention_score DESC""",
            (run["run_id"],),
        ).fetchall()

    alerts_list = [r["dossier"] for r in rows]
    return {
        "alerts": alerts_list,
        "total_alerts": len(alerts_list),
        **_run_metadata(run),
    }
