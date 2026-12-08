"""Toxicity and misinformation detection using ONNX models."""
import json
import logging
import re
import os
import numpy as np
from pathlib import Path
from typing import Optional, Dict, List, Tuple

logger = logging.getLogger(__name__)


DEFAULT_TOXICITY_MODEL = "unitary/toxic-bert"
DEFAULT_TOXICITY_REVISION = "main"
TOXICITY_LABELS = [
    "toxicity",
    "severe_toxicity",
    "obscene",
    "threat",
    "insult",
    "identity_attack",
    "sexual_explicit"
]

_MODEL_DIR = Path(os.environ.get(
    "SOCIALSCOPE_TOXICITY_MODEL_DIR",
    str(Path(__file__).resolve().parents[2] / ".runtime/models/toxicity")
))


class ToxicityModel:
    """ONNX-based toxicity classifier for content moderation."""

    def __init__(
        self,
        model_dir: Optional[str] = None,
        model_name: str = DEFAULT_TOXICITY_MODEL,
        revision: str = DEFAULT_TOXICITY_REVISION,
        threshold: float = 0.5,
        use_onnx: bool = True,
    ):
        self.model_dir = Path(model_dir) if model_dir else _MODEL_DIR
        self.model_name = model_name
        self.revision = revision
        self.threshold = threshold
        self.use_onnx = use_onnx
        self._session = None
        self._tokenizer = None
        self._input_names: set[str] = set()
        self._labels = TOXICITY_LABELS
        self._load_model()

    def _load_model(self):
        """Load ONNX model and tokenizer."""
        if not self.use_onnx:
            return

        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            onnx_path = self.model_dir / "model.onnx"
            tokenizer_path = self.model_dir / "tokenizer.json"
            config_path = self.model_dir / "config.json"

            if onnx_path.exists() and tokenizer_path.exists():
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                self._session = ort.InferenceSession(str(onnx_path), sess_options=options, providers=["CPUExecutionProvider"])
                self._input_names = {inp.name for inp in self._session.get_inputs()}
                self._tokenizer = Tokenizer.from_file(str(tokenizer_path))
                self._tokenizer.enable_truncation(max_length=512)

                if config_path.exists():
                    config = json.loads(config_path.read_text())
                    if "id2label" in config:
                        self._labels = [config["id2label"][str(i)] for i in range(len(config["id2label"]))]
            else:
                self._download_and_convert()
        except Exception:
            self._session = None
            self._tokenizer = None

    def _download_and_convert(self):
        """Download and convert HuggingFace model to ONNX (placeholder for CI/CD)."""
        try:
            from transformers import AutoTokenizer, AutoModelForSequenceClassification
            from optimum.onnxruntime import ORTModelForSequenceClassification

            self.model_dir.mkdir(parents=True, exist_ok=True)

            ort_model = ORTModelForSequenceClassification.from_pretrained(
                self.model_name,
                revision=self.revision,
                export=True,
            )
            tokenizer = AutoTokenizer.from_pretrained(self.model_name, revision=self.revision)

            ort_model.save_pretrained(str(self.model_dir))
            tokenizer.save_pretrained(str(self.model_dir))

            self._load_model()
        except Exception:
            pass

    def _preprocess(self, text: str) -> str:
        """Preprocess text for toxicity detection."""
        text = re.sub(r"https?://\S+|www\.\S+", " ", text)
        text = re.sub(r"@\w+", " ", text)
        return text.strip()

    def predict(self, text: str) -> Dict:
        """Predict toxicity scores for text."""
        if not text or not isinstance(text, str):
            return {
                "toxicity_score": 0.0,
                "is_toxic": False,
                "label_scores": {},
                "max_label": "none",
            }

        cleaned = self._preprocess(text)

        if self._session and self._tokenizer:
            try:
                return self._predict_onnx(cleaned)
            except Exception as exc:
                logger.warning("Toxicity ONNX inference failed, falling back to heuristic: %s", exc)

        return self._predict_heuristic(cleaned)

    def _predict_onnx(self, text: str) -> Dict:
        """Run ONNX inference."""
        encoded = self._tokenizer.encode(text)
        input_ids = np.array([encoded.ids], dtype=np.int64)
        attention_mask = np.array([encoded.attention_mask], dtype=np.int64)

        inputs = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        if "token_type_ids" in self._input_names:
            type_ids = getattr(encoded, "type_ids", None)
            if type_ids and len(type_ids) == len(encoded.ids):
                inputs["token_type_ids"] = np.array([type_ids], dtype=np.int64)
            else:
                inputs["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

        outputs = self._session.run(None, inputs)
        logits = outputs[0][0]

        # Sigmoid for multi-label
        probs = 1 / (1 + np.exp(-logits))
        probs = probs.astype(float)

        label_scores = {self._labels[i]: float(probs[i]) for i in range(len(self._labels))}
        max_idx = int(np.argmax(probs))
        max_label = self._labels[max_idx]
        max_score = float(probs[max_idx])

        is_toxic = max_score >= self.threshold

        return {
            "toxicity_score": max_score,
            "is_toxic": is_toxic,
            "label_scores": label_scores,
            "max_label": max_label,
        }

    def _predict_heuristic(self, text: str) -> Dict:
        """Heuristic fallback when model unavailable."""
        text_lower = text.lower()

        toxic_patterns = {
            "toxicity": [
                r"\b(hate|stupid|idiot|moron|dumb|trash|garbage|worthless|pathetic)\b",
                r"\b(kill|die|death|murder|suicide)\b",
                r"\b(fuck|shit|damn|bitch|bastard|asshole)\b",
            ],
            "severe_toxicity": [
                r"\b(kill yourself|kys|go die|should die)\b",
                r"\b(rape|molest|pedophile)\b",
            ],
            "obscene": [
                r"\b(fuck|shit|pussy|dick|cock|cunt)\b",
            ],
            "threat": [
                r"\b(i will|i'll|gonna|going to)\s+(kill|hurt|destroy|beat|fuck up)\b",
            ],
            "insult": [
                r"\b(you are|you're)\s+(stupid|idiot|dumb|ugly|worthless)\b",
            ],
            "identity_attack": [
                r"\b(nigger|faggot|tranny|kike|chink|spic|raghead)\b",
            ],
            "sexual_explicit": [
                r"\b(porn|sex|fuck|blowjob|handjob)\b",
            ],
        }

        label_scores = {}
        for label, patterns in toxic_patterns.items():
            score = 0.0
            for pattern in patterns:
                matches = len(re.findall(pattern, text_lower))
                score += matches * 0.3
            label_scores[label] = min(1.0, score)

        max_label = max(label_scores, key=label_scores.get)
        max_score = label_scores[max_label]
        is_toxic = max_score >= self.threshold

        return {
            "toxicity_score": max_score,
            "is_toxic": is_toxic,
            "label_scores": label_scores,
            "max_label": max_label,
        }

    def predict_batch(self, texts: List[str]) -> List[Dict]:
        """Predict toxicity for multiple texts."""
        return [self.predict(text) for text in texts]


def create_toxicity_model(
    model_dir: Optional[str] = None,
    model_name: str = DEFAULT_TOXICITY_MODEL,
    threshold: float = 0.5,
    use_onnx: bool = True,
) -> ToxicityModel:
    """Factory to create toxicity model."""
    return ToxicityModel(
        model_dir=model_dir,
        model_name=model_name,
        threshold=threshold,
        use_onnx=use_onnx,
    )


def analyze_toxicity(text: str, model: Optional[ToxicityModel] = None) -> Dict:
    """Convenience function to analyze toxicity."""
    if model is None:
        model = create_toxicity_model()
    return model.predict(text)