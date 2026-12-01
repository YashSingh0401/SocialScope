import os
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app.db.connection import _load_env_fallback, connect
from backend.app.main import app
from backend.app.services.rate_limit import rate_limiter
from pipelines.analytics_worker import process_next_job


class _StubAnalyzer:
    def analyze(self, text: str) -> dict:
        return {
            "language": "en",
            "sentiment": "negative" if "outage" in text.lower() else "neutral",
            "sentiment_status": "predicted",
            "entities": [],
            "emotion": "neutral",
        }


class WorkspaceIsolationTests(unittest.TestCase):
    def setUp(self):
        _load_env_fallback()
        rate_limiter.reset()
        self.client = TestClient(app)
        self.suffix = uuid4().hex[:8]
        self.created_emails = []
        self.created_workspaces = []
        self.created_datasets = []

    def tearDown(self):
        rate_limiter.reset()
        if not os.environ.get("DATABASE_URL"):
            return
        try:
            with connect() as conn:
                for ds_id in self.created_datasets:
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
                    conn.execute("DELETE FROM model_runs WHERE dataset_version_id LIKE %s", (f"{ds_id}%",))
                    conn.execute("DELETE FROM analysis_jobs WHERE dataset_id = %s", (ds_id,))
                    conn.execute(
                        "DELETE FROM dataset_events WHERE version_id IN (SELECT version_id FROM dataset_versions WHERE dataset_id = %s)",
                        (ds_id,),
                    )
                    conn.execute("DELETE FROM dataset_versions WHERE dataset_id = %s", (ds_id,))
                    conn.execute("DELETE FROM datasets WHERE dataset_id = %s", (ds_id,))

                for wid in self.created_workspaces:
                    conn.execute("DELETE FROM export_jobs WHERE workspace_id = %s", (wid,))
                    conn.execute(
                        "DELETE FROM investigation_decisions WHERE investigation_id IN (SELECT investigation_id FROM investigations WHERE workspace_id = %s)",
                        (wid,),
                    )
                    conn.execute("DELETE FROM investigations WHERE workspace_id = %s", (wid,))
                    conn.execute("DELETE FROM workspace_invites WHERE workspace_id = %s", (wid,))
                    conn.execute("DELETE FROM workspace_memberships WHERE workspace_id = %s", (wid,))
                    conn.execute("DELETE FROM workspaces WHERE workspace_id = %s", (wid,))

                for email in self.created_emails:
                    conn.execute(
                        "DELETE FROM user_sessions WHERE user_id IN (SELECT user_id FROM users WHERE email = %s)",
                        (email,),
                    )
                    conn.execute("DELETE FROM users WHERE email = %s", (email,))
        except Exception:
            pass

    def test_unauthenticated_returns_401_with_request_id(self):
        res = self.client.get("/v1/workspaces/default-workspace/datasets")
        self.assertEqual(res.status_code, 401)
        self.assertIn("request_id", res.json())
        self.assertTrue(res.headers.get("X-Request-ID"))

    def test_cross_workspace_isolation_pagination_invites_exports_and_rate_limit(self):
        if not os.environ.get("DATABASE_URL"):
            self.skipTest("DATABASE_URL not configured")

        email_a = f"alice_{self.suffix}@test.local"
        email_b = f"bob_{self.suffix}@test.local"
        self.created_emails.extend([email_a, email_b])

        reg_a = self.client.post("/v1/auth/register", json={
            "email": email_a, "display_name": "Alice", "password": "password123"
        })
        self.assertEqual(reg_a.status_code, 201)
        tok_a = reg_a.json()["token"]
        hdr_a = {"Authorization": f"Bearer {tok_a}"}

        reg_b = self.client.post("/v1/auth/register", json={
            "email": email_b, "display_name": "Bob", "password": "password123"
        })
        self.assertEqual(reg_b.status_code, 201)
        tok_b = reg_b.json()["token"]
        hdr_b = {"Authorization": f"Bearer {tok_b}"}

        # Create isolated workspaces
        ws_a = f"ws_a_{self.suffix}"
        ws_b = f"ws_b_{self.suffix}"
        self.created_workspaces.extend([ws_a, ws_b])

        self.assertEqual(
            self.client.post("/v1/workspaces", headers=hdr_a, json={"name": "Alpha", "workspace_id": ws_a}).status_code,
            201,
        )
        self.assertEqual(
            self.client.post("/v1/workspaces", headers=hdr_b, json={"name": "Beta", "workspace_id": ws_b}).status_code,
            201,
        )

        # User A creates dataset + imports 2 events
        ds_res = self.client.post(
            f"/v1/workspaces/{ws_a}/datasets",
            headers=hdr_a,
            json={"name": f"pilot_{self.suffix}", "description": "Isolated pilot"},
        )
        self.assertEqual(ds_res.status_code, 201)
        ds_id = ds_res.json()["dataset_id"]
        self.created_datasets.append(ds_id)

        batch = [
            {
                "platform": "reddit",
                "source_id": f"rd-iso-{self.suffix}-1",
                "actor_ref": "u/alpha_user",
                "timestamp": "2026-11-28T11:00:00Z",
                "text": "Substation outage noticed in sector 1",
                "hashtags": ["#outage"],
                "interactions": [],
            },
            {
                "platform": "youtube",
                "source_id": f"yt-iso-{self.suffix}-2",
                "actor_ref": "AlphaChannel",
                "timestamp": "2026-11-28T11:05:00Z",
                "text": "Substation outage livestream commentary",
                "hashtags": ["#outage"],
                "interactions": [],
            },
        ]
        imp = self.client.post(
            f"/v1/workspaces/{ws_a}/datasets/{ds_id}/versions/imports",
            headers={**hdr_a, "Idempotency-Key": f"k-{self.suffix}"},
            json={"events": batch},
        )
        self.assertEqual(imp.status_code, 202)
        ver_a = imp.json()["version_id"]
        job_id = imp.json()["job_id"]

        # Drain worker so snapshot is published
        while True:
            done_id = process_next_job(_StubAnalyzer(), worker_id=f"iso-worker-{self.suffix}")
            if not done_id or done_id == job_id:
                break

        # Validate UTC filter enforcement (422 without leaking payload)
        bad_time = self.client.get(
            f"/v1/workspaces/{ws_a}/evidence?dataset_version={ver_a}&since=2026-11-28T00:00:00",
            headers=hdr_a,
        )
        self.assertEqual(bad_time.status_code, 422)
        self.assertIn("request_id", bad_time.json())

        # Cursor pagination on /evidence
        p1 = self.client.get(
            f"/v1/workspaces/{ws_a}/evidence?dataset_version={ver_a}&limit=1",
            headers=hdr_a,
        )
        self.assertEqual(p1.status_code, 200)
        self.assertEqual(p1.json()["eligible_count"], 2)
        self.assertTrue(p1.json()["has_more"])
        cursor = p1.json()["next_cursor"]
        p2 = self.client.get(
            f"/v1/workspaces/{ws_a}/evidence?dataset_version={ver_a}&limit=1&cursor={cursor}",
            headers=hdr_a,
        )
        self.assertEqual(p2.status_code, 200)
        self.assertEqual(len(p2.json()["items"]), 1)
        self.assertNotEqual(p1.json()["items"][0]["event_id"], p2.json()["items"][0]["event_id"])

        # Investigation & decision concurrency
        inv_id = f"inv_iso_{self.suffix}"
        self.assertEqual(
            self.client.post(
                f"/v1/workspaces/{ws_a}/investigations",
                headers=hdr_a,
                json={"id": inv_id, "alert_id": "alert_1", "topic": "Outage Probe", "verdict": "INVESTIGATING"},
            ).status_code,
            201,
        )
        dec_ok = self.client.post(
            f"/v1/workspaces/{ws_a}/investigations/{inv_id}/decisions",
            headers=hdr_a,
            json={"decision": "CONFIRMED", "note": "Verified", "expected_revision": 1},
        )
        self.assertEqual(dec_ok.status_code, 200)
        dec_stale = self.client.post(
            f"/v1/workspaces/{ws_a}/investigations/{inv_id}/decisions",
            headers=hdr_a,
            json={"decision": "DISMISSED", "note": "Stale", "expected_revision": 1},
        )
        self.assertEqual(dec_stale.status_code, 409)

        # Report export job & short-lived download verification
        rep = self.client.post(
            f"/v1/workspaces/{ws_a}/reports",
            headers=hdr_a,
            json={"dataset_version": ver_a, "investigation_id": inv_id, "format": "markdown"},
        )
        self.assertEqual(rep.status_code, 201)
        dl_url = rep.json()["download_url"]
        exp_id = rep.json()["export_id"]

        # User A downloads with valid token
        dl_ok = self.client.get(dl_url, headers=hdr_a)
        self.assertEqual(dl_ok.status_code, 200)
        self.assertIn("Outage Probe", dl_ok.text)

        # Wrong token rejected with 403
        self.assertEqual(
            self.client.get(f"/v1/workspaces/{ws_a}/reports/{exp_id}/download?token=bad_tok", headers=hdr_a).status_code,
            403,
        )

        # --- Cross-Workspace Isolation Checks (User B probing User A) ---
        self.assertEqual(
            self.client.get(f"/v1/workspaces/{ws_a}/evidence?dataset_version={ver_a}", headers=hdr_b).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(f"/v1/workspaces/{ws_a}/investigations/{inv_id}", headers=hdr_b).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(dl_url, headers=hdr_b).status_code,
            403,
        )
        # User B trying User A's dataset_version inside User B's own workspace -> 404
        self.assertEqual(
            self.client.get(f"/v1/workspaces/{ws_b}/evidence?dataset_version={ver_a}", headers=hdr_b).status_code,
            404,
        )

        # --- Invite Acceptance & Role Check ---
        inv_res = self.client.post(
            f"/v1/workspaces/{ws_a}/invites",
            headers=hdr_a,
            json={"email": email_b, "role": "viewer"},
        )
        self.assertEqual(inv_res.status_code, 201)
        inv_token = inv_res.json()["invite_token"]

        acc_res = self.client.post(f"/v1/invites/{inv_token}/accept", headers=hdr_b)
        self.assertEqual(acc_res.status_code, 200)

        # Now Bob (viewer) can read ws_a evidence, but gets 403 on analyst mutation!
        self.assertEqual(
            self.client.get(f"/v1/workspaces/{ws_a}/evidence?dataset_version={ver_a}", headers=hdr_b).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/v1/workspaces/{ws_a}/investigations",
                headers=hdr_b,
                json={"alert_id": "a2", "topic": "Viewer mutation attempt"},
            ).status_code,
            403,
        )

        # --- Rate Limiter (429 + Retry-After) ---
        rate_limiter.reset()
        orig_limit = rate_limiter.default_limit
        rate_limiter.default_limit = 2
        try:
            self.assertEqual(self.client.get(f"/v1/workspaces/{ws_a}/datasets", headers=hdr_a).status_code, 200)
            self.assertEqual(self.client.get(f"/v1/workspaces/{ws_a}/datasets", headers=hdr_a).status_code, 200)
            rl = self.client.get(f"/v1/workspaces/{ws_a}/datasets", headers=hdr_a)
            self.assertEqual(rl.status_code, 429)
            self.assertTrue(int(rl.headers.get("Retry-After", "0")) >= 1)
        finally:
            rate_limiter.default_limit = orig_limit
