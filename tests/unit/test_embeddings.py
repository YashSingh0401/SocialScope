import unittest
import numpy as np
from ml.embeddings.embedder import TextEmbedder, get_embedder
from ml.embeddings.sentence_embedder import SentenceEmbedder


class EmbedderTests(unittest.TestCase):
    def setUp(self):
        self.embedder = TextEmbedder(dimension=32)

    def test_generates_normalized_vectors(self):
        texts = [
            "Heavy traffic reported on the main expressway due to protests.",
            "Demonstrators gather near city hall demanding policy reform.",
            "Traffic jams continue across all major highway corridors."
        ]
        vectors = self.embedder.fit_transform(texts)
        self.assertEqual(vectors.shape, (3, 32))

        # Check L2 norm is ~1.0 for each vector
        norms = np.linalg.norm(vectors, axis=1)
        for norm in norms:
            self.assertAlmostEqual(norm, 1.0, places=3)

    def test_handles_empty_and_noise_inputs(self):
        texts = ["", "   ", "http://example.com @user"]
        vectors = self.embedder.fit_transform(texts)
        self.assertEqual(vectors.shape, (3, 32))

    def test_transform_matches_fit_transform_shape(self):
        train = ["News updates on emergency response", "Medical teams deployed to disaster site"]
        test = ["New emergency alerts issued for flood areas", "Completely unrelated culinary recipe"]
        train_vectors = self.embedder.fit_transform(train)
        test_vectors = self.embedder.transform(test)
        self.assertEqual(test_vectors.shape, (2, 32))
        # Ensure transform preserves alignment with train vector space without re-fitting
        sim_emergency = float(np.dot(train_vectors[0], test_vectors[0]))
        sim_unrelated = float(np.dot(train_vectors[0], test_vectors[1]))
        self.assertGreater(sim_emergency, sim_unrelated)

    def test_hindi_devanagari_tokenization_similarity(self):
        texts = [
            "पावर ग्रिड पर साइबर हमला हुआ है।",
            "बिजली ग्रिड सुरक्षा पर बड़ी रिपोर्ट जारी।",
            "आज शाम क्रिकेट मैच का सीधा प्रसारण होगा।"
        ]
        vectors = self.embedder.fit_transform(texts)
        self.assertEqual(vectors.shape, (3, 32))
        self.assertGreater(float(np.dot(vectors[0], vectors[1])), float(np.dot(vectors[0], vectors[2])))

    def test_auto_embedder_uses_onnx_sentence_embeddings_and_crosslingual_similarity(self):
        embedder = get_embedder(backend="auto")
        if not isinstance(embedder, SentenceEmbedder):
            self.skipTest("ONNX embedding model not installed in .runtime/models/embeddings")

        vectors = embedder.fit_transform([
            "Power grid outage in Sector 4 causing massive blackout.",
            "बिजली ग्रिड और सबस्टेशन में भारी फॉल्ट से बत्ती गुल।",
            "Stock market hits record highs after central bank rate pause.",
        ])
        self.assertIsNotNone(embedder._onnx_session)
        self.assertEqual(vectors.shape, (3, 384))
        self.assertGreater(float(np.dot(vectors[0], vectors[1])), float(np.dot(vectors[0], vectors[2])))
        self.assertGreater(float(np.dot(vectors[0], vectors[1])), 0.35)

        second = get_embedder(backend="auto")
        second.fit_transform(["Power grid outage"])
        self.assertIs(embedder._onnx_session, second._onnx_session)


if __name__ == "__main__":
    unittest.main()
