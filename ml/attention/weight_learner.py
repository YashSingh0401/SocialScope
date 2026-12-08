"""Data-driven attention weight learning from feedback signals."""
import json
import os
import numpy as np
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline


MODEL_DIR = Path(os.environ.get(
    'SOCIALSCOPE_ATTENTION_MODEL_DIR',
    str(Path(__file__).resolve().parents[2] / '.runtime/models/attention')
))

WEIGHTS_FILE = MODEL_DIR / 'learned_weights.json'
SCALER_FILE = MODEL_DIR / 'scaler.pkl'

DEFAULT_WEIGHTS = {
    'w_growth': 0.20,
    'w_sentiment': 0.15,
    'w_network': 0.15,
    'w_cross_platform': 0.10,
    'w_anomaly': 0.15,
    'w_toxicity': 0.15,
    'w_urgency': 0.10,
}

SIGNAL_NAMES = [
    'growth',
    'sentiment_shift',
    'network_expansion',
    'cross_platform',
    'behavior_anomaly',
    'toxicity',
    'urgency',
]

SIGNAL_TO_WEIGHT_KEY = {
    'growth': 'w_growth',
    'sentiment_shift': 'w_sentiment',
    'network_expansion': 'w_network',
    'cross_platform': 'w_cross_platform',
    'behavior_anomaly': 'w_anomaly',
    'toxicity': 'w_toxicity',
    'urgency': 'w_urgency',
}


class AttentionWeightLearner:
    """
    Learns optimal attention weights from historical feedback data.
    Uses logistic regression to predict severity from signals.
    """

    def __init__(self, weights_file: Optional[Union[str, Path]] = None):
        self.weights_file = Path(weights_file) if weights_file else WEIGHTS_FILE
        self.weights = DEFAULT_WEIGHTS.copy()
        self.is_fitted = False
        self.scaler = StandardScaler()
        self.model = None
        self._load_weights()

    def _load_weights(self):
        """Load learned weights from disk."""
        if self.weights_file.exists():
            try:
                data = json.loads(self.weights_file.read_text())
                loaded = data.get('weights', DEFAULT_WEIGHTS)
                self.weights = {**DEFAULT_WEIGHTS, **{k: float(v) for k, v in loaded.items() if k in DEFAULT_WEIGHTS}}
                self.is_fitted = bool(data.get('is_fitted', False))
            except Exception:
                self.weights = DEFAULT_WEIGHTS.copy()
                self.is_fitted = False

    def _save_weights(self):
        """Save learned weights to disk."""
        try:
            self.weights_file.parent.mkdir(parents=True, exist_ok=True)
            data = {
                'weights': self.weights,
                'is_fitted': self.is_fitted,
            }
            self.weights_file.write_text(json.dumps(data, indent=2))
        except Exception:
            pass

    def prepare_features(self, samples: List[Dict]) -> Tuple[np.ndarray, np.ndarray]:
        """
        Prepare feature matrix and labels from samples.

        Samples format:
        {
            'growth': float,
            'sentiment_shift': float,
            'network_expansion': float,
            'cross_platform': float,
            'behavior_anomaly': float,
            'toxicity': float,
            'urgency': float,
            'expected_severity': 'LOW'|'MEDIUM'|'HIGH'|'CRITICAL'
        }
        """
        X = []
        y = []

        severity_map = {'LOW': 0, 'MEDIUM': 1, 'HIGH': 2, 'CRITICAL': 3}

        for sample in samples:
            features = []
            for signal in SIGNAL_NAMES:
                features.append(sample.get(signal, 0.0))
            X.append(features)

            severity = sample.get('expected_severity', 'LOW')
            y.append(severity_map.get(severity, 0))

        return np.array(X), np.array(y)

    def fit(self, samples: List[Dict]) -> Dict:
        """
        Learn weights from labeled samples.

        Uses ordinal logistic regression to learn signal importance.
        """
        if len(samples) < 10:
            return {'status': 'insufficient_samples', 'min_required': 10}

        X, y = self.prepare_features(samples)

        # Fit scaler
        X_scaled = self.scaler.fit_transform(X)

        # Train multinomial classifier (lbfgs defaults to multinomial in modern scikit-learn)
        self.model = LogisticRegression(
            solver='lbfgs',
            max_iter=1000,
            C=1.0,
            random_state=42
        )
        self.model.fit(X_scaled, y)

        # Extract weights from coefficients (average across classes)
        coef = self.model.coef_  # shape: (n_classes, n_features)
        avg_coef = np.mean(np.abs(coef), axis=0)  # Average magnitude across classes

        # Normalize to sum to 1
        if avg_coef.sum() > 0:
            normalized = avg_coef / avg_coef.sum()
        else:
            normalized = np.ones(len(SIGNAL_NAMES)) / len(SIGNAL_NAMES)

        # Update weights using canonical weight keys matching AttentionEngine
        self.weights = {}
        for i, signal in enumerate(SIGNAL_NAMES):
            weight_key = SIGNAL_TO_WEIGHT_KEY[signal]
            self.weights[weight_key] = float(normalized[i])

        self.is_fitted = True
        self._save_weights()

        return {
            'status': 'fitted',
            'samples': len(samples),
            'weights': self.weights,
            'feature_importance': dict(zip(SIGNAL_NAMES, normalized.tolist())),
            'accuracy': float(self.model.score(X_scaled, y)),
        }

    def predict_severity(self, signals: Dict[str, float]) -> str:
        """Predict severity from signals using learned model."""
        if not self.is_fitted or self.model is None:
            # Fallback to threshold-based
            return self._threshold_severity(signals)

        features = np.array([[signals.get(s, 0.0) for s in SIGNAL_NAMES]])
        features_scaled = self.scaler.transform(features)
        pred = self.model.predict(features_scaled)[0]

        severity_map = {0: 'LOW', 1: 'MEDIUM', 2: 'HIGH', 3: 'CRITICAL'}
        return severity_map.get(pred, 'LOW')

    def predict_proba(self, signals: Dict[str, float]) -> Dict[str, float]:
        """Predict severity probabilities."""
        if not self.is_fitted or self.model is None:
            return {'LOW': 1.0, 'MEDIUM': 0.0, 'HIGH': 0.0, 'CRITICAL': 0.0}

        features = np.array([[signals.get(s, 0.0) for s in SIGNAL_NAMES]])
        features_scaled = self.scaler.transform(features)
        proba = self.model.predict_proba(features_scaled)[0]

        severity_map = {0: 'LOW', 1: 'MEDIUM', 2: 'HIGH', 3: 'CRITICAL'}
        return {severity_map[i]: float(p) for i, p in enumerate(proba)}

    def _threshold_severity(self, signals: Dict[str, float]) -> str:
        """Threshold-based severity (fallback)."""
        score = sum(
            self.weights.get(SIGNAL_TO_WEIGHT_KEY.get(k, f'w_{k}'), 0) * v
            for k, v in signals.items()
        ) * 100

        if score >= 75:
            return 'CRITICAL'
        elif score >= 55:
            return 'HIGH'
        elif score >= 35:
            return 'MEDIUM'
        return 'LOW'

    def get_weights(self) -> Dict[str, float]:
        """Get current weights."""
        return self.weights.copy()

    def reset_weights(self):
        """Reset to default weights."""
        self.weights = DEFAULT_WEIGHTS.copy()
        self.is_fitted = False
        self.model = None
        self._save_weights()

    def record_feedback_sample(
        self,
        signals: Dict[str, float],
        expected_severity: str,
        min_samples_to_refit: int = 10,
    ) -> Dict:
        """Append a labeled analyst feedback sample and refit once enough samples exist."""
        feedback_file = self.weights_file.parent / 'feedback_samples.json'
        samples: List[Dict] = []
        if feedback_file.exists():
            try:
                samples = json.loads(feedback_file.read_text())
            except Exception:
                samples = []

        sample = {s: float(signals.get(s, 0.0)) for s in SIGNAL_NAMES}
        sample['expected_severity'] = expected_severity
        samples.append(sample)

        try:
            self.weights_file.parent.mkdir(parents=True, exist_ok=True)
            feedback_file.write_text(json.dumps(samples, indent=2))
        except Exception:
            pass

        if len(samples) >= min_samples_to_refit:
            return self.fit(samples)
        return {'status': 'queued', 'samples': len(samples), 'min_required': min_samples_to_refit}


class OnlineWeightLearner:
    """
    Online learning version that updates weights incrementally.
    Uses exponential moving average for adaptive weight updates.
    """

    def __init__(self, alpha: float = 0.1):
        self.alpha = alpha
        self.weights = DEFAULT_WEIGHTS.copy()
        self.sample_count = 0

    def update(self, signals: Dict[str, float], expected_severity: str, predicted_severity: str):
        """Update weights based on prediction error."""
        severity_map = {'LOW': 0, 'MEDIUM': 1, 'HIGH': 2, 'CRITICAL': 3}
        expected = severity_map.get(expected_severity, 0)
        predicted = severity_map.get(predicted_severity, 0)

        error = expected - predicted
        if error == 0:
            return  # No update needed

        # Compute gradient: which signals would reduce error?
        # Signals that are high when error > 0 (under-predicted) should increase
        # Signals that are high when error < 0 (over-predicted) should decrease

        for signal in SIGNAL_NAMES:
            weight_key = SIGNAL_TO_WEIGHT_KEY[signal]
            signal_value = signals.get(signal, 0.0)
            # Gradient proportional to signal value * error
            gradient = signal_value * error * 0.01
            self.weights[weight_key] += self.alpha * gradient

        # Renormalize
        total = sum(self.weights.values())
        if total > 0:
            self.weights = {k: v / total for k, v in self.weights.items()}

        self.sample_count += 1

    def get_weights(self) -> Dict[str, float]:
        return self.weights.copy()


def create_weight_learner(mode: str = 'batch') -> Union[AttentionWeightLearner, OnlineWeightLearner]:
    """Factory to create weight learner."""
    if mode == 'online':
        return OnlineWeightLearner()
    return AttentionWeightLearner()