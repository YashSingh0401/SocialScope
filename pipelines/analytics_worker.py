"""Durable lease-based asynchronous analytics pipeline worker.

Produces event annotations, topic memberships, trend buckets, graph snapshots,
and alert evidence dossiers asynchronously under versioned model_runs.
"""

import os
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from backend.app.db.connection import connect
from graph.builder import GraphBuilder
from graph.serializers import serialize_to_cytoscape
from ml.attention.cib import CIBDetector
from ml.attention.evidence import assemble_evidence_dossier
from ml.attention.score import AttentionEngine
from ml.sentiment.registry import PIPELINE_VERSION
from ml.topics.clustering import TopicClusterer
from ml.topics.labeling import TopicLabeler
from ml.trends.detector import TrendDetector

ALGORITHM_VERSION = "socialscope-analytics-1.0"
DEFAULT_WORKSPACE = os.environ.get("WORKSPACE_ID", "default-workspace")
LEASE_SECONDS = 60


def claim_next_job(worker_id: str, lease_seconds: int = LEASE_SECONDS) -> dict | None:
    """Claims the next queued job or recovers an abandoned running job with expired lease."""
    now = datetime.now(timezone.utc)
    lease_until = now + timedelta(seconds=lease_seconds)

    with connect() as conn:
        row = conn.execute(
            """SELECT job_id, workspace_id, dataset_id, version_id, total_events, status, stage
               FROM analysis_jobs
               WHERE status = 'queued'
                  OR (status = 'running' AND lease_expires_at IS NOT NULL AND lease_expires_at < %s)
               ORDER BY created_at ASC
               LIMIT 1
               FOR UPDATE SKIP LOCKED""",
            (now,),
        ).fetchone()
        if not row:
            return None

        conn.execute(
            """UPDATE analysis_jobs
               SET status = 'running',
                   lease_owner = %s,
                   lease_expires_at = %s,
                   updated_at = %s
               WHERE job_id = %s""",
            (worker_id, lease_until, now, row["job_id"]),
        )
        conn.execute(
            "UPDATE dataset_versions SET status = 'running' WHERE version_id = %s",
            (row["version_id"],),
        )
        return dict(row)


def renew_lease(
    job_id: UUID | None,
    stage: str,
    processed_events: int | None = None,
    lease_seconds: int = LEASE_SECONDS,
    conn=None,
):
    """Checkpoints current pipeline stage and extends the worker lease."""
    if not job_id:
        return
    now = datetime.now(timezone.utc)
    lease_until = now + timedelta(seconds=lease_seconds)

    def _run(c):
        if processed_events is not None:
            c.execute(
                """UPDATE analysis_jobs
                   SET stage = %s, processed_events = %s, lease_expires_at = %s, updated_at = %s
                   WHERE job_id = %s AND status = 'running'""",
                (stage, processed_events, lease_until, now, job_id),
            )
        else:
            c.execute(
                """UPDATE analysis_jobs
                   SET stage = %s, lease_expires_at = %s, updated_at = %s
                   WHERE job_id = %s AND status = 'running'""",
                (stage, lease_until, now, job_id),
            )

    if conn is not None:
        _run(conn)
    else:
        with connect() as new_conn:
            _run(new_conn)


def fail_job(job_id: UUID, version_id: str, error_msg: str):
    """Marks a job and its version as failed without leaking raw event payloads."""
    now = datetime.now(timezone.utc)
    with connect() as conn:
        conn.execute(
            """UPDATE analysis_jobs
               SET status = 'failed',
                   errors = errors || %s::jsonb,
                   lease_owner = NULL,
                   lease_expires_at = NULL,
                   updated_at = %s
               WHERE job_id = %s""",
            (Jsonb([{"stage": "worker", "message": error_msg[:500], "at": now.isoformat()}]), now, job_id),
        )
        conn.execute(
            "UPDATE dataset_versions SET status = 'failed' WHERE version_id = %s",
            (version_id,),
        )


def _compute_and_publish_snapshot(
    events: list[dict],
    analyzer,
    workspace_id: str,
    dataset_version_id: str,
    job_id: UUID | None = None,
    dataset_id: str | None = None,
) -> str:
    """Executes all ML/graph stages and publishes one consistent model_run snapshot."""
    clusterer = TopicClusterer(min_samples=2)
    labeler = TopicLabeler(top_k_keywords=4)
    trend_detector = TrendDetector(spike_growth_threshold=1.5, min_spike_volume=3)
    graph_builder = GraphBuilder()
    cib_detector = CIBDetector()
    attention_engine = AttentionEngine()

    run_id = uuid4()
    now = datetime.now(timezone.utc)
    platforms = sorted(set(e.get("platform", "unknown") for e in events))
    params = {"min_samples": 2, "top_k_keywords": 4, "spike_growth_threshold": 1.5, "min_spike_volume": 3}
    input_snapshot = {"event_count": len(events), "platforms": platforms}

    # Stage 1: NLP annotations in memory, then batch persist with model_run start
    new_annotations = []
    processed = 0
    for ev in events:
        if not ev.get("analysis") and analyzer is not None:
            result = analyzer.analyze(ev["text"])
            ev["analysis"] = result
            new_annotations.append((ev["event_id"], PIPELINE_VERSION, Jsonb(result)))
        processed += 1

    with connect() as conn:
        conn.execute(
            """INSERT INTO model_runs
               (run_id, workspace_id, dataset_version_id, model_version, algorithm_version,
                input_snapshot, parameters, status, created_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 'running', %s)""",
            (
                run_id,
                workspace_id,
                dataset_version_id,
                PIPELINE_VERSION,
                ALGORITHM_VERSION,
                Jsonb(input_snapshot),
                Jsonb(params),
                now,
            ),
        )
        for ann in new_annotations:
            conn.execute(
                """INSERT INTO event_annotations(event_id, pipeline_version, result)
                   VALUES (%s, %s, %s) ON CONFLICT DO NOTHING""",
                ann,
            )
        renew_lease(job_id, "topics", processed_events=processed, conn=conn)

    # Stage 2: Topic clustering and memberships
    cluster_result = clusterer.cluster_events(events)
    clusters = cluster_result.get("clusters", {})
    cluster_events = cluster_result.get("cluster_events", {})

    topic_records = []
    membership_records = []
    for cid, info in sorted(clusters.items(), key=lambda x: x[1]["size"], reverse=True):
        ev_list = cluster_events[cid]
        label_data = labeler.label_cluster(ev_list, info.get("centroid"))
        topic_records.append(
            (
                run_id,
                int(cid),
                label_data["label"],
                Jsonb(label_data["keywords"]),
                int(info["size"]),
                label_data.get("exemplar_text"),
                str(label_data.get("exemplar_id")) if label_data.get("exemplar_id") is not None else None,
            )
        )
        for ev in ev_list:
            membership_records.append((run_id, int(cid), ev["event_id"]))

    # Stage 3: Trend detection
    day_counts: dict[str, int] = {}
    for ev in events:
        ts = ev["timestamp"]
        day_key = ts.astimezone(timezone.utc).strftime("%Y-%m-%d 00:00:00+00:00") if hasattr(ts, "astimezone") else str(ts)[:10]
        day_counts[day_key] = day_counts.get(day_key, 0) + 1
    timeline = [{"day": d, "count": day_counts[d]} for d in sorted(day_counts.keys())]
    enriched_trends = trend_detector.analyze_topic_timeline(timeline)

    # Stage 4: Interaction graph (explicit vs inferred edges, missing actors)
    missing_actors_count = sum(1 for ev in events if not ev.get("actor_ref"))
    graph = graph_builder.build_interaction_graph(events)
    graph_data = serialize_to_cytoscape(graph)

    explicit_edges_count = 0
    inferred_edges_count = 0
    for _, _, edata in graph.edges(data=True):
        kinds = edata.get("kinds", [])
        if any(k in {"reply", "share", "mention"} for k in kinds):
            explicit_edges_count += 1
        else:
            inferred_edges_count += 1

    graph_data["metrics"]["explicit_edges_count"] = explicit_edges_count
    graph_data["metrics"]["inferred_edges_count"] = inferred_edges_count
    graph_data["metrics"]["missing_actors_count"] = missing_actors_count

    # Stage 5: Attention scoring & Alert Dossiers
    alert_records = []
    if clusters:
        for cid, info in clusters.items():
            ev_list = cluster_events[cid]
            cib_res = cib_detector.analyze_coordination(ev_list)
            neg_count = sum(
                1 for e in ev_list
                if isinstance(e.get("analysis"), dict) and e["analysis"].get("sentiment") == "negative"
            )
            neg_ratio = (neg_count / len(ev_list)) if ev_list else 0.0
            plats = set(e.get("platform") for e in ev_list if e.get("platform"))
            growth_est = min(3.0, len(ev_list) / max(1.0, len(events) / max(1.0, len(clusters))))

            att_res = attention_engine.calculate_attention(
                growth_rate=growth_est,
                negative_sentiment_ratio=neg_ratio,
                community_count=graph_data["metrics"]["communities_count"],
                platform_count=len(plats),
                cib_score=cib_res["coordination_score"],
                total_volume=len(ev_list),
            )
            label_data = labeler.label_cluster(ev_list, info.get("centroid"))
            dossier = assemble_evidence_dossier(
                topic_label=label_data["label"],
                attention_result=att_res,
                cib_result=cib_res,
                events=ev_list,
                graph_metrics=graph_data["metrics"],
            )
            alert_id = f"alert_cluster_{cid}"
            dossier["alert_id"] = alert_id
            dossier["analyzed_volume"] = len(ev_list)
            dossier["topic_label"] = label_data["label"]
            dossier["threat_level"] = att_res["severity"]
            alert_records.append((run_id, alert_id, dossier))
    elif events:
        cib_res = cib_detector.analyze_coordination(events)
        neg_count = sum(
            1 for e in events
            if isinstance(e.get("analysis"), dict) and e["analysis"].get("sentiment") == "negative"
        )
        neg_ratio = (neg_count / len(events)) if events else 0.0
        plats = set(e.get("platform") for e in events if e.get("platform"))
        att_res = attention_engine.calculate_attention(
            growth_rate=1.0,
            negative_sentiment_ratio=neg_ratio,
            community_count=graph_data["metrics"]["communities_count"],
            platform_count=len(plats),
            cib_score=cib_res["coordination_score"],
            total_volume=len(events),
        )
        dossier = assemble_evidence_dossier(
            topic_label="General Conversation Scope",
            attention_result=att_res,
            cib_result=cib_res,
            events=events,
            graph_metrics=graph_data["metrics"],
        )
        dossier["alert_id"] = "alert_general"
        dossier["analyzed_volume"] = len(events)
        dossier["topic_label"] = "General Conversation Scope"
        dossier["threat_level"] = att_res["severity"]
        alert_records.append((run_id, "alert_general", dossier))

    # Stage 6: Atomic Publication
    pub_time = datetime.now(timezone.utc)
    with connect() as conn:
        for t in topic_records:
            conn.execute(
                """INSERT INTO topic_snapshots
                   (run_id, topic_id, label, keywords, size, exemplar_text, exemplar_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                t,
            )
        for m in membership_records:
            conn.execute(
                """INSERT INTO topic_memberships (run_id, topic_id, event_id)
                   VALUES (%s, %s, %s) ON CONFLICT DO NOTHING""",
                m,
            )
        for tr in enriched_trends:
            conn.execute(
                """INSERT INTO trend_snapshots
                   (run_id, day, volume_now, volume_baseline, growth_rate, is_spike)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (
                    run_id,
                    str(tr["day"]),
                    int(tr["volume_now"]),
                    float(tr["volume_baseline"]),
                    float(tr["growth_rate"]),
                    bool(tr["is_spike"]),
                ),
            )
        conn.execute(
            """INSERT INTO graph_snapshots
               (run_id, elements, metrics, explicit_edges_count, inferred_edges_count, missing_actors_count)
               VALUES (%s, %s, %s, %s, %s, %s)""",
            (
                run_id,
                Jsonb(graph_data["elements"]),
                Jsonb(graph_data["metrics"]),
                explicit_edges_count,
                inferred_edges_count,
                missing_actors_count,
            ),
        )
        for r_id, a_id, dos in alert_records:
            conn.execute(
                """INSERT INTO alert_snapshots
                   (run_id, alert_id, topic_label, attention_score, threat_level,
                    signals, cib_findings, patient_zero, top_amplifiers, analyzed_volume, dossier)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    r_id,
                    a_id,
                    dos["topic_label"],
                    int(dos["attention_score"]),
                    dos["threat_level"],
                    Jsonb(dos["signals"]),
                    Jsonb(dos["cib_evidence"]),
                    Jsonb(dos["patient_zero"]) if dos.get("patient_zero") else None,
                    Jsonb(dos["top_influencers"]),
                    int(dos["analyzed_volume"]),
                    Jsonb(dos),
                ),
            )

        # Mark previous runs for this version as superseded, publish new run
        conn.execute(
            """UPDATE model_runs SET status = 'superseded'
               WHERE workspace_id = %s AND dataset_version_id = %s AND status = 'published'""",
            (workspace_id, dataset_version_id),
        )
        conn.execute(
            "UPDATE model_runs SET status = 'published', published_at = %s WHERE run_id = %s",
            (pub_time, run_id),
        )

        if dataset_id:
            conn.execute(
                "UPDATE dataset_versions SET status = 'succeeded', published_at = %s WHERE version_id = %s",
                (pub_time, dataset_version_id),
            )
            conn.execute(
                "UPDATE datasets SET active_version_id = %s WHERE dataset_id = %s",
                (dataset_version_id, dataset_id),
            )
        if job_id:
            conn.execute(
                """UPDATE analysis_jobs
                   SET status = 'succeeded', stage = 'completed', processed_events = %s,
                       lease_owner = NULL, lease_expires_at = NULL, updated_at = %s, completed_at = %s
                   WHERE job_id = %s""",
                (len(events), pub_time, pub_time, job_id),
            )

    return str(run_id)


def process_next_job(analyzer, worker_id: str = "analytics-worker-1") -> str | None:
    """Claims and executes one queued/abandoned analysis_job. Returns job_id or None."""
    job = claim_next_job(worker_id)
    if not job:
        return None

    job_id = job["job_id"]
    version_id = job["version_id"]
    try:
        with connect() as conn:
            events = conn.execute(
                """SELECT e.event_id, e.platform, e.source_id, e.actor_ref, e.timestamp,
                          e.text, e.payload, a.result AS analysis
                   FROM dataset_events de
                   JOIN events e ON e.event_id = de.event_id
                   LEFT JOIN event_annotations a ON a.event_id = e.event_id AND a.pipeline_version = %s
                   WHERE de.version_id = %s
                   ORDER BY e.timestamp ASC""",
                (PIPELINE_VERSION, version_id),
            ).fetchall()

        _compute_and_publish_snapshot(
            events=events,
            analyzer=analyzer,
            workspace_id=job["workspace_id"],
            dataset_version_id=version_id,
            job_id=job_id,
            dataset_id=job["dataset_id"],
        )
        return str(job_id)
    except Exception as exc:
        fail_job(job_id, version_id, str(exc))
        raise


def refresh_live_stream_if_needed(analyzer, workspace_id: str = DEFAULT_WORKSPACE) -> str | None:
    """Automatic mode helper: builds a 'live-stream' snapshot if new events arrived."""
    with connect() as conn:
        stats = conn.execute(
            "SELECT count(*) AS cnt, max(ingested_at) AS latest_ingest FROM events"
        ).fetchone()
        total_events = int(stats["cnt"])
        latest_ingest = stats["latest_ingest"]
        if total_events == 0:
            return None

        last_run = conn.execute(
            """SELECT run_id, published_at, input_snapshot
               FROM model_runs
               WHERE workspace_id = %s AND dataset_version_id = 'live-stream' AND status = 'published'
               ORDER BY published_at DESC LIMIT 1""",
            (workspace_id,),
        ).fetchone()

        if last_run:
            prev_count = (last_run.get("input_snapshot") or {}).get("event_count", 0)
            if prev_count == total_events and last_run["published_at"] >= latest_ingest:
                return None

        events = conn.execute(
            """SELECT e.event_id, e.platform, e.source_id, e.actor_ref, e.timestamp,
                      e.text, e.payload, a.result AS analysis
               FROM events e
               LEFT JOIN event_annotations a ON a.event_id = e.event_id AND a.pipeline_version = %s
               ORDER BY e.timestamp DESC LIMIT 500""",
            (PIPELINE_VERSION,),
        ).fetchall()

    return _compute_and_publish_snapshot(
        events=events,
        analyzer=analyzer,
        workspace_id=workspace_id,
        dataset_version_id="live-stream",
    )
