import unittest
from fastapi.testclient import TestClient

from backend.app.main import app


class InvestigationApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_unknown_investigation_returns_404(self):
        res = self.client.get("/analytics/investigations/unknown_id_99999")
        self.assertEqual(res.status_code, 404)
        self.assertIn("not found", res.json()["detail"].lower())

    def test_create_and_fetch_investigation(self):
        payload = {
            "id": "inv_test_001",
            "alert_id": "alert_test_001",
            "topic": "Suspicious Activity",
            "verdict": "INVESTIGATING",
            "analyst": "Analyst Alice",
            "notes": "Initial review underway",
        }
        create_res = self.client.post("/analytics/investigations", json=payload)
        self.assertEqual(create_res.status_code, 200)
        self.assertEqual(create_res.json()["status"], "logged")

        get_res = self.client.get("/analytics/investigations/inv_test_001")
        self.assertEqual(get_res.status_code, 200)
        data = get_res.json()
        self.assertEqual(data["topic"], "Suspicious Activity")
        self.assertEqual(data["revision"], 1)

    def test_decision_with_revision_control(self):
        # Create investigation
        inv_id = "inv_concurrency_test"
        self.client.post("/analytics/investigations", json={
            "id": inv_id,
            "alert_id": "alert_c1",
            "topic": "Bot Infiltration",
            "verdict": "INVESTIGATING",
        })

        # Successful update with matching expected revision (1)
        decision_res = self.client.post(f"/analytics/investigations/{inv_id}/decisions", json={
            "decision": "CONFIRMED",
            "note": "Verified coordinated bot network.",
            "expected_revision": 1,
            "analyst": "Senior Analyst Bob",
        })
        self.assertEqual(decision_res.status_code, 200)
        self.assertEqual(decision_res.json()["status"], "recorded")
        self.assertEqual(decision_res.json()["entry"]["revision"], 2)

        # Stale update with old expected revision (1 instead of 2) -> 409 Conflict
        stale_res = self.client.post(f"/analytics/investigations/{inv_id}/decisions", json={
            "decision": "DISMISSED",
            "note": "Late conflicting decision.",
            "expected_revision": 1,
            "analyst": "Analyst Charlie",
        })
        self.assertEqual(stale_res.status_code, 409)
        self.assertIn("stale edit conflict", stale_res.json()["detail"].lower())

    def test_unknown_report_returns_404(self):
        res = self.client.get("/analytics/reports/non_existent_alert_xyz")
        self.assertEqual(res.status_code, 404)

    def test_platform_analysis_endpoint(self):
        res = self.client.get("/analytics/platforms/reddit")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["platform"], "Reddit")
        self.assertIn("metrics", data)
        self.assertIn("timeline", data)
