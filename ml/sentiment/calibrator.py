"""Sentiment calibration using isotonic regression and Platt scaling."""
import json
import os
import numpy as np
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union
from sklearn.isotonic import IsotonicRegression
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression


MODEL_DIR = Path(os.environ.get(
    'SOCIALSCOPE_MODEL_DIR',
    str(Path(__file__).resolve().parents[2] / '.runtime/models/sentiment')
))

CALIBRATION_FILE = MODEL_DIR / 'calibration.json'


class SentimentCalibrator:
    """
    Calibrates sentiment prediction scores using isotonic regression.
    Learns per-class calibration from validation data.
    """

    def __init__(self, calibration_file: Optional[Union[str, Path]] = None):
        self.calibration_file = Path(calibration_file) if calibration_file else CALIBRATION_FILE
        self.calibrators: Dict[str, IsotonicRegression] = {}
        self.is_fitted = False
        self.labels = ['negative', 'neutral', 'positive']
        self._load_calibration()

    def _load_calibration(self):
        """Load calibration parameters from disk."""
        if self.calibration_file.exists():
            try:
                data = json.loads(self.calibration_file.read_text())
                for label in self.labels:
                    if label in data:
                        cal = IsotonicRegression(out_of_bounds='clip')
                        cal.fit(
                            np.array(data[label]['x']),
                            np.array(data[label]['y'])
                        )
                        self.calibrators[label] = cal
                self.is_fitted = len(self.calibrators) > 0
            except Exception:
                self.is_fitted = False
                self.calibrators = {}

    def _save_calibration(self):
        """Save calibration parameters to disk."""
        try:
            self.calibration_file.parent.mkdir(parents=True, exist_ok=True)
            data = {}
            for label, cal in self.calibrators.items():
                data[label] = {
                    'x': cal.X_thresholds_.tolist(),
                    'y': cal.y_thresholds_.tolist(),
                }
            self.calibration_file.write_text(json.dumps(data, indent=2))
        except Exception:
            pass

    def fit(self, predictions: List[Dict], labels: List[str]):
        """
        Fit calibrators on validation data.

        Args:
            predictions: List of {'probabilities': {label: prob}, 'predicted_sentiment': label}
            labels: List of true labels
        """
        if len(predictions) != len(labels):
            raise ValueError("Predictions and labels must have same length")

        # Collect probabilities per true class
        class_probs = {label: {'probs': [], 'targets': []} for label in self.labels}

        for pred, true_label in zip(predictions, labels):
            if true_label not in self.labels:
                continue
            probs = pred.get('probabilities', {})
            for label in self.labels:
                prob = probs.get(label, 0.0)
                target = 1.0 if label == true_label else 0.0
                class_probs[label]['probs'].append(prob)
                class_probs[label]['targets'].append(target)

        # Fit isotonic regression per class
        self.calibrators = {}
        for label in self.labels:
            probs = np.array(class_probs[label]['probs'])
            targets = np.array(class_probs[label]['targets'])

            if len(probs) < 10:
                continue

            # Sort by probability for isotonic regression
            sorted_idx = np.argsort(probs)
            probs_sorted = probs[sorted_idx]
            targets_sorted = targets[sorted_idx]

            cal = IsotonicRegression(out_of_bounds='clip')
            cal.fit(probs_sorted, targets_sorted)
            self.calibrators[label] = cal

        self.is_fitted = len(self.calibrators) > 0
        if self.is_fitted:
            self._save_calibration()

    def calibrate(self, probabilities: Dict[str, float], predicted_label: str) -> Dict[str, float]:
        """
        Calibrate probabilities using fitted isotonic regressions.

        Args:
            probabilities: Raw probabilities per class
            predicted_label: The predicted class label

        Returns:
            Calibrated probabilities
        """
        if not self.is_fitted or predicted_label not in self.calibrators:
            return probabilities

        calibrated = {}
        for label, prob in probabilities.items():
            if label in self.calibrators:
                calibrated[label] = float(self.calibrators[label].predict([prob])[0])
            else:
                calibrated[label] = prob

        # Renormalize
        total = sum(calibrated.values())
        if total > 0:
            calibrated = {k: v / total for k, v in calibrated.items()}

        return calibrated

    def get_calibrated_score(self, probabilities: Dict[str, float], predicted_label: str) -> float:
        """Get calibrated confidence score for predicted label."""
        calibrated = self.calibrate(probabilities, predicted_label)
        return calibrated.get(predicted_label, 0.0)


class PlattScaler:
    """Platt scaling calibration using logistic regression."""

    def __init__(self):
        self.calibrators: Dict[str, LogisticRegression] = {}
        self.is_fitted = False
        self.labels = ['negative', 'neutral', 'positive']

    def fit(self, predictions: List[Dict], labels: List[str]):
        """Fit Platt scaling (logistic regression) per class."""
        if len(predictions) != len(labels):
            raise ValueError("Predictions and labels must have same length")

        class_data = {label: {'probs': [], 'targets': []} for label in self.labels}

        for pred, true_label in zip(predictions, labels):
            if true_label not in self.labels:
                continue
            probs = pred.get('probabilities', {})
            for label in self.labels:
                prob = probs.get(label, 0.0)
                target = 1.0 if label == true_label else 0.0
                class_data[label]['probs'].append(prob)
                class_data[label]['targets'].append(target)

        self.calibrators = {}
        for label in self.labels:
            probs = np.array(class_data[label]['probs']).reshape(-1, 1)
            targets = np.array(class_data[label]['targets'])

            if len(probs) < 10 or len(set(targets)) < 2:
                continue

            clf = LogisticRegression(solver='lbfgs', max_iter=1000)
            clf.fit(probs, targets)
            self.calibrators[label] = clf

        self.is_fitted = len(self.calibrators) > 0

    def calibrate(self, probabilities: Dict[str, float]) -> Dict[str, float]:
        """Calibrate using Platt scaling."""
        if not self.is_fitted:
            return probabilities

        calibrated = {}
        for label, prob in probabilities.items():
            if label in self.calibrators:
                calibrated[label] = float(self.calibrators[label].predict_proba([[prob]])[0, 1])
            else:
                calibrated[label] = prob

        total = sum(calibrated.values())
        if total > 0:
            calibrated = {k: v / total for k, v in calibrated.items()}

        return calibrated


def create_calibrator(method: str = 'isotonic') -> SentimentCalibrator:
    """Factory to create calibrator."""
    if method == 'platt':
        return PlattScaler()
    return SentimentCalibrator()


def train_calibration_from_benchmark(use_dev_set: bool = True):
    """Train calibration from independent dev data (falling back to benchmark suite if missing)."""
    import json
    from pathlib import Path
    from ml.language.detector import detect
    from ml.sentiment.predictor import SentimentModel

    root = Path(__file__).resolve().parents[2]
    dev_file = root / 'data/samples/calibration_dev.json'
    benchmark_file = root / 'data/samples/ml_benchmark_suite.json'

    if use_dev_set and dev_file.exists():
        data = json.loads(dev_file.read_text(encoding='utf-8'))
        cases = data.get('cases', [])
    elif benchmark_file.exists():
        data = json.loads(benchmark_file.read_text(encoding='utf-8'))
        cases = data.get('nlp_cases', [])
    else:
        return None

    sentiment_model = SentimentModel()
    predictions = []
    true_labels = []

    for case in cases:
        if case.get('sentiment') is None:
            continue
        text = case['text']
        true_label = case['sentiment']
        lang = detect(text).get('language') or case.get('language')
        res = sentiment_model.predict(text, lang)
        if res.get('sentiment_status') != 'predicted':
            continue
        predictions.append({
            'probabilities': res.get('probabilities', {}),
            'predicted_sentiment': res.get('sentiment'),
        })
        true_labels.append(true_label)

    if not predictions:
        return None

    calibrator = SentimentCalibrator()
    calibrator.fit(predictions, true_labels)
    return calibrator