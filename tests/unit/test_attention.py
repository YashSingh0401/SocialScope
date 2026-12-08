import unittest
from ml.attention.cib import CIBDetector
from ml.attention.score import AttentionEngine
from ml.attention.evidence import assemble_evidence_dossier


class AttentionTests(unittest.TestCase):
    def setUp(self):
        self.cib_detector = CIBDetector(time_window_seconds=120, text_similarity_threshold=0.7)
        self.engine = AttentionEngine()

    def test_cib_detects_copypasta_campaign(self):
        # 4 different accounts posting identical propaganda within 30 seconds
        coordinated_events = [
            {"actor_ref": "bot_1", "text": "Breaking urgent announcement: city power grid failure nationwide!", "timestamp": "2026-11-17T10:00:05Z"},
            {"actor_ref": "bot_2", "text": "Breaking urgent announcement: city power grid failure nationwide!", "timestamp": "2026-11-17T10:00:15Z"},
            {"actor_ref": "bot_3", "text": "Breaking urgent announcement: city power grid failure nationwide!", "timestamp": "2026-11-17T10:00:25Z"},
            {"actor_ref": "bot_4", "text": "Breaking urgent announcement: city power grid failure nationwide!", "timestamp": "2026-11-17T10:00:40Z"}
        ]

        result = self.cib_detector.analyze_coordination(coordinated_events)
        self.assertTrue(result["is_coordinated"])
        self.assertGreater(result["coordination_score"], 0.5)
        self.assertGreaterEqual(len(result["flagged_actors"]), 2)
        self.assertGreater(len(result["reasons"]), 0)

    def test_cib_organic_traffic_not_flagged(self):
        organic_events = [
            {"actor_ref": "citizen_1", "text": "Enjoying the warm sunny afternoon in the park.", "timestamp": "2026-11-17T10:00:00Z"},
            {"actor_ref": "citizen_2", "text": "Traffic on ring road is unusually clear today.", "timestamp": "2026-11-17T10:45:00Z"},
            {"actor_ref": "citizen_3", "text": "Does anyone know when the library opens tomorrow?", "timestamp": "2026-11-17T11:30:00Z"}
        ]

        result = self.cib_detector.analyze_coordination(organic_events)
        self.assertFalse(result["is_coordinated"])
        self.assertLess(result["coordination_score"], 0.2)

    def test_attention_score_scales_with_severity(self):
        # Calm scenario
        calm = self.engine.calculate_attention(
            growth_rate=0.1,
            negative_sentiment_ratio=0.1,
            community_count=1,
            platform_count=1,
            cib_score=0.0,
            total_volume=50
        )
        self.assertLess(calm["attention_score"], 35)
        self.assertEqual(calm["severity"], "LOW")

        # Crisis scenario: 3x growth, 85% negative sentiment, 4 communities, 3 platforms, CIB botnet
        crisis = self.engine.calculate_attention(
            growth_rate=3.0,
            negative_sentiment_ratio=0.85,
            community_count=4,
            platform_count=3,
            cib_score=0.9,
            total_volume=100
        )
        self.assertGreaterEqual(crisis["attention_score"], 75)
        self.assertEqual(crisis["severity"], "CRITICAL")
        self.assertGreater(len(crisis["reasons"]), 2)

    def test_evidence_dossier_identifies_patient_zero(self):
        events = [
            {"event_id": "ev-late", "actor_ref": "amplifier", "platform": "x", "timestamp": "2026-11-17T12:00:00Z", "text": "Viral rumor!"},
            {"event_id": "ev-early", "actor_ref": "source_zero", "platform": "telegram", "timestamp": "2026-11-17T09:00:00Z", "text": "Initial leaked rumor."}
        ]

        attention = {"attention_score": 82, "severity": "CRITICAL", "reasons": ["High velocity"], "signals": {}}
        cib = {"is_coordinated": False, "coordination_score": 0.1, "flagged_actors": [], "reasons": []}

        dossier = assemble_evidence_dossier("Power Outage", attention, cib, events)
        self.assertEqual(dossier["patient_zero"]["event_id"], "ev-early")
        self.assertEqual(dossier["patient_zero"]["actor_ref"], "source_zero")
        self.assertEqual(dossier["patient_zero"]["platform"], "telegram")

    def test_attention_seven_signal_and_weight_learner_schema_alignment(self):
        import tempfile
        from pathlib import Path
        from ml.attention.score import AttentionEngine
        from ml.attention.weight_learner import AttentionWeightLearner, DEFAULT_WEIGHTS

        engine = AttentionEngine(use_learned_weights=False)
        res = engine.calculate_attention(
            growth_rate=3.0,
            negative_sentiment_ratio=0.9,
            community_count=5,
            platform_count=3,
            cib_score=0.8,
            toxicity_score=0.9,
            urgency_score=0.85,
            total_volume=100,
        )
        self.assertEqual(res["severity"], "CRITICAL")
        self.assertEqual(engine.predict_severity_from_signals(res["signals"]), "CRITICAL")

        with tempfile.TemporaryDirectory() as tmpdir:
            weights_file = Path(tmpdir) / "learned_weights.json"
            learner = AttentionWeightLearner(weights_file=weights_file)
            samples = [
                {
                    "growth": v, "sentiment_shift": v, "network_expansion": v,
                    "cross_platform": v, "behavior_anomaly": v, "toxicity": v, "urgency": v,
                    "expected_severity": sev,
                }
                for _ in range(3)
                for v, sev in [(0.05, "LOW"), (0.4, "MEDIUM"), (0.65, "HIGH"), (0.95, "CRITICAL")]
            ]
            fit_res = learner.fit(samples)
            self.assertEqual(fit_res["status"], "fitted")
            self.assertEqual(set(fit_res["weights"].keys()), set(DEFAULT_WEIGHTS.keys()))
            self.assertAlmostEqual(sum(fit_res["weights"].values()), 1.0, places=5)

            reloaded_engine = AttentionEngine(use_learned_weights=True, weight_learner=AttentionWeightLearner(weights_file=weights_file))
            self.assertAlmostEqual(reloaded_engine.w_sentiment, fit_res["weights"]["w_sentiment"], places=5)
            self.assertAlmostEqual(reloaded_engine.w_toxicity, fit_res["weights"]["w_toxicity"], places=5)

    def test_compute_event_attention_uses_all_seven_signals_when_present(self):
        from ml.attention.score import AttentionEngine, compute_event_attention

        eng = AttentionEngine(use_learned_weights=False)
        res = compute_event_attention(
            [
                {"platform": "reddit", "analysis": {"sentiment": "negative", "toxicity_score": 0.9, "is_contagion_risk": True, "emotion_scores": {"anger": 0.7, "fear": 0.2}}},
                {"platform": "youtube", "analysis": {"sentiment": "negative", "toxicity_score": 0.8, "is_contagion_risk": True, "emotion_scores": {"anger": 0.6, "fear": 0.2}}},
                {"platform": "x", "analysis": {"sentiment": "negative", "toxicity_score": 0.85, "is_contagion_risk": True, "emotion_scores": {"anger": 0.7, "fear": 0.1}}},
                {"platform": "reddit", "analysis": {"sentiment": "negative", "toxicity_score": 0.75, "is_contagion_risk": True, "emotion_scores": {"anger": 0.65, "fear": 0.15}}},
            ],
            eng,
            {"coordination_score": 0.9},
            community_count=5,
            total_dataset_volume=4,
            cluster_count=3,
        )
        self.assertGreater(res["signals"]["toxicity"], 0.8)
        self.assertEqual(res["signals"]["urgency"], 1.0)
        self.assertEqual(res["severity"], "CRITICAL")

    def test_cib_prefix_index_matches_exact_jaccard_and_scales(self):
        from ml.attention.cib import CIBDetector

        cib = CIBDetector(text_similarity_threshold=0.75)
        events = [
            {
                "event_id": f"org-{i}",
                "actor_ref": f"org_user_{i}",
                "timestamp": "2026-12-08T10:00:00Z",
                "text": f"Distinct report section_{i} covering neighborhood_{i*7} topic_{i*13} schedule_{i*29} remarks_{i*31}",
            }
            for i in range(400)
        ] + [
            {
                "event_id": f"bot-{j}",
                "actor_ref": f"bot_{j}",
                "timestamp": f"2026-12-08T10:00:0{j}Z",
                "text": "Synchronized emergency blackout alert share now sector nine",
            }
            for j in range(6)
        ]
        res = cib.analyze_coordination(events)
        self.assertEqual(res["flagged_actors"], [f"bot_{j}" for j in range(6)])

    def test_record_feedback_sample_queues_and_refits(self):
        import tempfile
        from pathlib import Path
        from ml.attention.weight_learner import AttentionWeightLearner

        with tempfile.TemporaryDirectory() as td:
            wl = AttentionWeightLearner(weights_file=Path(td) / "learned_weights.json")
            for i in range(11):
                res = wl.record_feedback_sample(
                    {"growth": (i % 4) / 3.0, "sentiment_shift": (i % 4) / 3.0, "network_expansion": 0.5, "cross_platform": 0.5, "behavior_anomaly": 0.5, "toxicity": 0.2, "urgency": 0.2},
                    ["LOW", "MEDIUM", "HIGH", "CRITICAL"][i % 4],
                    min_samples_to_refit=10,
                )
            self.assertEqual(res["status"], "fitted")
            self.assertTrue(wl.is_fitted)


if __name__ == "__main__":
    unittest.main()
