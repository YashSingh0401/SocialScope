import os
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app.db.connection import _load_env_fallback
from backend.app.main import app
from pipelines.analytics_worker import process_next_job


class _StubAnalyzer:
    def analyze(self, text: str) -> dict:
        return {
            "language": "en",
            "sentiment": "negative" if "outage" in text.lower() or "breach" in text.lower() else "neutral",
            "sentiment_status": "predicted",
            "entities": [],
            "emotion": "anger" if "outage" in text.lower() else "neutral",
        }


class DatasetsAndJobsTests(unittest.TestCase):
    def setUp(self):
        _load_env_fallback()
        self.client = TestClient(app)
        self.created_dataset_ids = []

    def tearDown(self):
        if os.environ.get("DATABASE_URL") and self.created_dataset_ids:
            from backend.app.db.connection import connect
            try:
                with connect() as conn:
                    for ds_id in self.created_dataset_ids:
                        conn.execute(
                            "DELETE FROM alert_snapshots WHERE run_id IN (SELECT run_id FROM model_runs WHERE dataset_version_id LIKE %s)",
                            (f"{ds_id}%",),
                        )
                        conn.execute(
                            "DELETE FROM graph_snapshots WHERE run_id IN (SELECT run_id FROM model_runs WHERE dataset_version_id LIKE %s)",
                            (f"{ds_id}%",),
                        )
                        conn.execute(
                            "DELETE FROM trend_snapshots WHERE run_id IN (SELECT run_id FROM model_runs WHERE dataset_version_id LIKE %s)",
                            (f"{ds_id}%",),
                        )
                        conn.execute(
                            "DELETE FROM topic_memberships WHERE run_id IN (SELECT run_id FROM model_runs WHERE dataset_version_id LIKE %s)",
                            (f"{ds_id}%",),
                        )
                        conn.execute(
                            "DELETE FROM topic_snapshots WHERE run_id IN (SELECT run_id FROM model_runs WHERE dataset_version_id LIKE %s)",
                            (f"{ds_id}%",),
                        )
                        conn.execute(
                            "DELETE FROM model_runs WHERE dataset_version_id LIKE %s",
                            (f"{ds_id}%",),
                        )
                        conn.execute("DELETE FROM analysis_jobs WHERE dataset_id = %s", (ds_id,))
                        conn.execute(
                            "DELETE FROM dataset_events WHERE version_id IN (SELECT version_id FROM dataset_versions WHERE dataset_id = %s)",
                            (ds_id,),
                        )
                        conn.execute("DELETE FROM dataset_versions WHERE dataset_id = %s", (ds_id,))
                        conn.execute("DELETE FROM datasets WHERE dataset_id = %s", (ds_id,))
            except Exception:
                pass

    def test_openapi_registers_dataset_and_job_routes(self):
        paths = self.client.get("/openapi.json").json()["paths"]
        self.assertIn("/datasets", paths)
        self.assertIn("/datasets/{dataset_id}/versions/imports", paths)
        self.assertIn("/jobs/{job_id}", paths)

    def test_unknown_dataset_and_job_return_404(self):
        if not os.environ.get("DATABASE_URL"):
            self.skipTest("DATABASE_URL not configured")
        self.assertEqual(self.client.get("/datasets/ds_nonexistent_999").status_code, 404)
        self.assertEqual(self.client.get(f"/jobs/{uuid4()}").status_code, 404)

    def test_full_dataset_import_idempotency_worker_and_snapshot_serving(self):
        if not os.environ.get("DATABASE_URL"):
            self.skipTest("DATABASE_URL not configured")

        suffix = uuid4().hex[:8]
        ds_name = f"phase2-test-ds-{suffix}"

        # 1. Create dataset
        ds_res = self.client.post("/datasets", json={"name": ds_name, "description": "Phase 2 test"})
        self.assertEqual(ds_res.status_code, 201)
        dataset_id = ds_res.json()["dataset_id"]
        self.created_dataset_ids.append(dataset_id)

        # 2. Submit versioned import -> 202 + job_id
        events_batch = [
            {
                "platform": "reddit",
                "source_id": f"rd-p2-{suffix}-1",
                "actor_ref": "u/grid_watch",
                "timestamp": "2026-11-28T10:00:00Z",
                "text": "Power outage reported at Sector 4 grid substation #blackout",
                "hashtags": ["#blackout"],
                "interactions": [
                    {"kind": "mention", "target_type": "actor", "target_source_id": "u/power_ops", "target_platform": "reddit"}
                ],
            },
            {
                "platform": "youtube",
                "source_id": f"yt-p2-{suffix}-2",
                "actor_ref": "CivicNews",
                "timestamp": "2026-11-28T10:05:00Z",
                "text": "Power outage reported at Sector 4 grid substation #blackout",
                "hashtags": ["#blackout"],
                "interactions": [],
            },
            {
                "platform": "reddit",
                "source_id": f"rd-p2-{suffix}-3",
                "actor_ref": None,
                "timestamp": "2026-11-28T10:10:00Z",
                "text": "Grid substation outage updates and official maintenance check #grid",
                "hashtags": ["#grid"],
                "interactions": [],
            },
        ]

        idem_key = f"idem-{suffix}"
        imp_res = self.client.post(
            f"/datasets/{dataset_id}/versions/imports",
            headers={"Idempotency-Key": idem_key},
            json={"events": events_batch},
        )
        self.assertEqual(imp_res.status_code, 202)
        imp_data = imp_res.json()
        job_id = imp_data["job_id"]
        version_id = imp_data["version_id"]
        self.assertEqual(imp_data["status"], "queued")

        # 3. Same key + same payload -> idempotent replay 202
        replay_res = self.client.post(
            f"/datasets/{dataset_id}/versions/imports",
            headers={"Idempotency-Key": idem_key},
            json={"events": events_batch},
        )
        self.assertEqual(replay_res.status_code, 202)
        self.assertTrue(replay_res.json()["idempotent_replay"])
        self.assertEqual(replay_res.json()["job_id"], job_id)

        # 4. Same key + modified payload -> 409 Conflict
        modified_batch = list(events_batch)
        modified_batch[0] = {**events_batch[0], "text": "Completely altered payload"}
        conflict_res = self.client.post(
            f"/datasets/{dataset_id}/versions/imports",
            headers={"Idempotency-Key": idem_key},
            json={"events": modified_batch},
        )
        self.assertEqual(conflict_res.status_code, 409)

        # 5. Run durable analytics worker until our queued job completes
        processed_ids = []
        while True:
            done_id = process_next_job(_StubAnalyzer(), worker_id=f"test-worker-{suffix}")
            if not done_id:
                break
            processed_ids.append(done_id)
            if done_id == job_id:
                break
        self.assertIn(job_id, processed_ids)

        # 6. Check GET /jobs/{job_id}
        job_status = self.client.get(f"/jobs/{job_id}")
        self.assertEqual(job_status.status_code, 200)
        j_data = job_status.json()
        self.assertEqual(j_data["status"], "succeeded")
        self.assertEqual(j_data["stage"], "completed")
        self.assertEqual(j_data["totals"]["processed_events"], 3)

        # 7. Verify Read APIs serve from immutable published snapshot
        topics_res = self.client.get(f"/analytics/topics?dataset_version={version_id}")
        self.assertEqual(topics_res.status_code, 200)
        self.assertEqual(topics_res.json()["served_from"], "snapshot")
        self.assertEqual(topics_res.json()["dataset_version"], version_id)

        trends_res = self.client.get(f"/analytics/trends?dataset_version={version_id}")
        self.assertEqual(trends_res.status_code, 200)
        self.assertEqual(trends_res.json()["served_from"], "snapshot")

        net_res = self.client.get(f"/analytics/network?dataset_version={version_id}")
        self.assertEqual(net_res.status_code, 200)
        self.assertEqual(net_res.json()["served_from"], "snapshot")
        self.assertEqual(net_res.json()["explicit_edges_count"], 1)
        self.assertEqual(net_res.json()["missing_actors_count"], 1)

        alerts_res = self.client.get(f"/analytics/alerts?dataset_version={version_id}")
        self.assertEqual(alerts_res.status_code, 200)
        self.assertEqual(alerts_res.json()["served_from"], "snapshot")
        self.assertGreaterEqual(alerts_res.json()["total_alerts"], 1)
