"""Sentiment prediction with learned calibration."""
import json
import re
import os
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
from ml.sentiment.registry import MODEL_DIR, SUPPORTED_LANGUAGES
from ml.sentiment.calibrator import SentimentCalibrator


_CALIBRATION_BIASES = {'negative': 0.05, 'neutral': -0.02, 'positive': -0.03}
_CALIBRATION_SCALE = 0.95


class SentimentModel:
    def __init__(self):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(
            str(MODEL_DIR / 'model_quantized.onnx'),
            sess_options=options,
            providers=['CPUExecutionProvider']
        )
        self.tokenizer = Tokenizer.from_file(str(MODEL_DIR / 'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=256)
        config = json.loads((MODEL_DIR / 'config.json').read_text())
        self.labels = {int(k): v.lower() for k, v in config['id2label'].items()}
        if set(self.labels.values()) != {'negative', 'neutral', 'positive'}:
            raise ValueError('Unexpected sentiment label mapping')

        # Initialize calibrator
        self.calibrator = SentimentCalibrator()
        self._use_learned_calibration = self.calibrator.is_fitted

    def _calibrate_score_fixed(self, raw_score: float, sentiment_label: str) -> float:
        """Applies fixed temperature scaling / bias correction (fallback)."""
        bias = _CALIBRATION_BIASES.get(sentiment_label, 0.0)
        return max(0.0, min(1.0, raw_score * _CALIBRATION_SCALE + bias))

    def _calibrate_score_learned(self, probabilities: dict, sentiment_label: str) -> float:
        """Uses learned isotonic calibration."""
        if not self._use_learned_calibration or sentiment_label not in self.calibrator.calibrators:
            return self._calibrate_score_fixed(
                probabilities.get(sentiment_label, 0.0),
                sentiment_label
            )
        return self.calibrator.get_calibrated_score(probabilities, sentiment_label)

    def predict(self, text, language):
        if language not in SUPPORTED_LANGUAGES:
            return {
                'sentiment': None,
                'sentiment_score': None,
                'probabilities': {},
                'sentiment_status': 'unsupported_language',
                'truncated': False,
                'calibrated_score': None
            }

        text = re.sub(r'https?://\S+', 'http', text)
        text = re.sub(r'@\w+', '@user', text)

        tokens = self.tokenizer.encode(text)
        values = {
            'input_ids': np.array([tokens.ids], dtype=np.int64),
            'attention_mask': np.array([tokens.attention_mask], dtype=np.int64)
        }
        logits = self.session.run(
            None,
            {i.name: values[i.name] for i in self.session.get_inputs()}
        )[0][0]

        probs = np.exp(logits - logits.max())
        probs = probs / probs.sum()

        best = int(np.argmax(probs))
        raw_score = float(probs[best])
        predicted_label = self.labels[best]
        probabilities = {self.labels[i]: float(v) for i, v in enumerate(probs)}

        # Use learned calibration if available (updates probability vector cleanly), fallback to fixed scalar calibration
        if self._use_learned_calibration:
            calibrated_probs = self.calibrator.calibrate(probabilities, predicted_label)
            calibrated_score = float(calibrated_probs.get(predicted_label, raw_score))
        else:
            calibrated_probs = probabilities
            calibrated_score = self._calibrate_score_fixed(raw_score, predicted_label)

        return {
            'sentiment': predicted_label,
            'sentiment_score': raw_score,
            'probabilities': calibrated_probs,
            'sentiment_status': 'predicted',
            'truncated': bool(tokens.overflowing),
            'calibrated_score': calibrated_score
        }

    def reload_calibrator(self):
        """Reload calibrator from disk (for hot-reloading updated calibration)."""
        self.calibrator = SentimentCalibrator()
        self._use_learned_calibration = self.calibrator.is_fitted