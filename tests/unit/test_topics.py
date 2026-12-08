import unittest
from ml.embeddings.embedder import TextEmbedder
from ml.embeddings.sentence_embedder import SentenceEmbedder
from ml.topics.clustering import TopicClusterer
from ml.topics.labeling import TopicLabeler


class TopicTests(unittest.TestCase):
    def setUp(self):
        self.embedder = TextEmbedder(dimension=32)
        self.clusterer = TopicClusterer(embedder=self.embedder, distance_threshold=0.96, min_samples=2)
        self.labeler = TopicLabeler(top_k_keywords=4)

    def test_clusters_semantically_related_posts(self):
        events = [
            # Topic A: Earthquake and rescue operations
            {"event_id": "ev-1", "text": "Earthquake reported near the coast. Search and rescue teams mobilized."},
            {"event_id": "ev-2", "text": "Massive earthquake tremors felt. Emergency rescue workers dispatched."},
            {"event_id": "ev-3", "text": "Coast hit by earthquake. Rescue operations underway for victims."},
            # Topic B: Financial markets / crypto
            {"event_id": "ev-4", "text": "Stock market hits new record highs as inflation drops."},
            {"event_id": "ev-5", "text": "Crypto and stocks rally strongly following market interest rate cuts."}
        ]

        result = self.clusterer.cluster_events(events)
        clusters = result["clusters"]

        # Expect at least one or two distinct clusters formed
        self.assertGreater(len(clusters), 0)
        self.assertEqual(result["total_events"], 5)

        # Verify cluster labeling
        first_cluster_id = list(clusters.keys())[0]
        cluster_events = result["cluster_events"][first_cluster_id]
        centroid = clusters[first_cluster_id]["centroid"]

        label_info = self.labeler.label_cluster(cluster_events, centroid)
        self.assertIn("keywords", label_info)
        self.assertGreater(len(label_info["keywords"]), 0)
        self.assertIn("exemplar_text", label_info)
        self.assertTrue(len(label_info["label"]) > 0)

    def test_handles_insufficient_samples(self):
        events = [{"event_id": "ev-solo", "text": "A lone random post without peers."}]
        result = self.clusterer.cluster_events(events)
        self.assertEqual(len(result["clusters"]), 0)
        self.assertEqual(result["noise_count"], 1)
        self.assertEqual(result["event_cluster_map"]["ev-solo"], -1)

    def test_labeler_strips_urls_and_handles_devanagari(self):
        events = [
            {"event_id": "u1", "text": "Gemini Antigravity release notes https://goo.gle/4ksWkXA @dev_team"},
            {"event_id": "u2", "text": "Building Gemini Antigravity agents https://goo.gle/3VdpIH1"},
        ]
        label_info = self.labeler.label_cluster(events)
        joined = " ".join(label_info["keywords"]).lower()
        for noise in ("http", "https", "goo", "gle", "dev_team"):
            self.assertNotIn(noise, joined)
        self.assertIn("gemini", joined)

        hi_events = [
            {"event_id": "h1", "text": "पावर ग्रिड सबस्टेशन पर बिजली बाधित होने की जांच।"},
            {"event_id": "h2", "text": "बिजली और पावर ग्रिड सुरक्षा की समीक्षा बैठक।"},
        ]
        hi_label = self.labeler.label_cluster(hi_events)
        self.assertTrue(any("ग्रिड" in k or "बिजली" in k for k in hi_label["keywords"]))

    def test_default_clusterer_backend_threshold_and_crosslingual_grouping(self):
        tfidf_clusterer = TopicClusterer(embedder=TextEmbedder(dimension=32), min_samples=2)
        self.assertEqual(tfidf_clusterer._embedder_backend, "tfidf_svd")
        self.assertAlmostEqual(tfidf_clusterer._get_distance_threshold(), 0.95)

        auto_clusterer = TopicClusterer(min_samples=2)
        if not isinstance(auto_clusterer.embedder, SentenceEmbedder):
            self.skipTest("ONNX embedding model not installed in .runtime/models/embeddings")

        self.assertAlmostEqual(auto_clusterer._get_distance_threshold(), 0.70)
        res = auto_clusterer.cluster_events([
            {"event_id": "1", "text": "Power grid substation outage reported in Sector 4."},
            {"event_id": "2", "text": "बिजली ग्रिड और सबस्टेशन फॉल्ट से कई इलाकों में अंधेरा।"},
            {"event_id": "3", "text": "Global stock markets rally as central bank pauses interest rate hikes."},
            {"event_id": "4", "text": "Equity indices surge after inflation cools and central bank holds rates."},
        ])
        self.assertEqual(len(res["clusters"]), 2)
        self.assertEqual(res["event_cluster_map"]["1"], res["event_cluster_map"]["2"])
        self.assertEqual(res["event_cluster_map"]["3"], res["event_cluster_map"]["4"])
        self.assertNotEqual(res["event_cluster_map"]["1"], res["event_cluster_map"]["3"])


if __name__ == "__main__":
    unittest.main()
