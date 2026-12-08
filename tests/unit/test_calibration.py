import tempfile
import unittest
from pathlib import Path
from ml.sentiment.calibrator import SentimentCalibrator
from ml.sentiment.predictor import SentimentModel


class CalibrationTests(unittest.TestCase):
    def test_isotonic_calibrator_fits_persists_and_normalizes(self):
        preds = []
        labels = []
        for i in range(15):
            lbl = ["negative", "neutral", "positive"][i % 3]
            p_raw = 0.7 + 0.015 * i
            rem = (1.0 - p_raw) / 2.0
            probs = {k: (p_raw if k == lbl else rem) for k in ["negative", "neutral", "positive"]}
            preds.append({"probabilities": probs, "predicted_sentiment": lbl})
            labels.append(lbl)

        with tempfile.TemporaryDirectory() as tmpdir:
            cal_path = Path(tmpdir) / "calibration.json"
            cal = SentimentCalibrator(calibration_file=cal_path)
            cal.fit(preds, labels)
            self.assertTrue(cal.is_fitted)
            self.assertTrue(cal_path.exists())

            reloaded = SentimentCalibrator(calibration_file=cal_path)
            self.assertTrue(reloaded.is_fitted)
            calibrated = reloaded.calibrate({"negative": 0.8, "neutral": 0.1, "positive": 0.1}, "negative")
            self.assertAlmostEqual(sum(calibrated.values()), 1.0, places=5)

    def test_runtime_sentiment_calibrator_status_consistent(self):
        sm = SentimentModel()
        res = sm.predict("Power outage reported across downtown sector.", "en")
        self.assertEqual(res["sentiment"], "negative")
        self.assertAlmostEqual(sum(res["probabilities"].values()), 1.0, places=4)
        self.assertGreaterEqual(res["calibrated_score"], 0.0)
        self.assertLessEqual(res["calibrated_score"], 1.0)


if __name__ == "__main__":
    unittest.main()
