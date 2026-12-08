import unittest
from ml.misinformation.toxicity import ToxicityModel


class ToxicityTests(unittest.TestCase):
    def test_onnx_inference_passes_token_type_ids(self):
        model = ToxicityModel()
        if not (model._session and model._tokenizer):
            self.skipTest("Toxicity ONNX model not installed in .runtime/models/toxicity")

        if "token_type_ids" in model._input_names:
            res = model._predict_onnx("You are a stupid idiot and I hate everything you stand for!")
            self.assertTrue(res["is_toxic"])
            self.assertGreater(res["label_scores"].get("insult", 0.0), 0.5)
            self.assertGreater(res["toxicity_score"], 0.8)

    def test_benign_text_not_flagged_toxic(self):
        model = ToxicityModel()
        res = model.predict("The metro service was on time today in Delhi.")
        self.assertFalse(res["is_toxic"])
        self.assertLess(res["toxicity_score"], 0.2)


if __name__ == "__main__":
    unittest.main()
