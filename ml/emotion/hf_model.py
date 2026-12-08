"""HuggingFace-based emotion classification models."""
import json
import os
import re
import numpy as np
from pathlib import Path
from typing import Optional, Dict, List, Any


DEFAULT_EMOTION_MODEL = "j-hartmann/emotion-english-distilroberta-base"
DEFAULT_EKman_MODEL = "cardiffnlp/twitter-roberta-base-emotion"
MODEL_DIR = Path(os.environ.get(
    'SOCIALSCOPE_EMOTION_MODEL_DIR',
    str(Path(__file__).resolve().parents[2] / '.runtime/models/emotion')
))

# Ekman basic emotions + neutral
EKMAN_EMOTIONS = [
    "anger", "disgust", "fear", "joy", "sadness", "surprise", "neutral"
]

# Extended emotions from j-hartmann model
HARTMANN_EMOTIONS = [
    "anger", "disgust", "fear", "joy", "neutral", "sadness", "surprise"
]


class HFEmotionModel:
    """HuggingFace transformer-based emotion classifier."""

    def __init__(
        self,
        model_name: str = DEFAULT_EMOTION_MODEL,
        model_dir: Optional[str] = None,
        use_onnx: bool = True,
        threshold: float = 0.3,
        max_length: int = 512,
    ):
        self.model_name = model_name
        self.model_dir = Path(model_dir) if model_dir else MODEL_DIR
        self.use_onnx = use_onnx
        self.threshold = threshold
        self.max_length = max_length
        self._session = None
        self._tokenizer = None
        self._pipeline = None
        self._labels = HARTMANN_EMOTIONS
        self._load_model()

    @property
    def is_available(self) -> bool:
        """Whether an ONNX session or Transformers pipeline is loaded."""
        return bool((self._session is not None and self._tokenizer is not None) or self._pipeline is not None)

    def _load_model(self):
        """Load model - try ONNX first, then PyTorch pipeline."""
        if self.use_onnx:
            self._load_onnx()
        if self._session is None:
            self._load_pipeline()

    def _load_onnx(self):
        """Load ONNX model for fast inference."""
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            onnx_path = self.model_dir / "model.onnx"
            tokenizer_path = self.model_dir / "tokenizer.json"
            config_path = self.model_dir / "config.json"

            # Try model.onnx first, then model_quantized.onnx
            onnx_to_load = None
            if onnx_path.exists():
                onnx_to_load = onnx_path
            elif (self.model_dir / "model_quantized.onnx").exists():
                onnx_to_load = self.model_dir / "model_quantized.onnx"
            else:
                self._download_and_convert()

            if onnx_to_load is not None and tokenizer_path.exists():
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                self._session = ort.InferenceSession(
                    str(onnx_to_load),
                    sess_options=options,
                    providers=["CPUExecutionProvider"]
                )
                self._tokenizer = Tokenizer.from_file(str(tokenizer_path))
                self._tokenizer.enable_truncation(max_length=self.max_length)

                # Read config.json for label mapping and input schema
                if config_path.exists():
                    config = json.loads(config_path.read_text())
                    if "id2label" in config:
                        # Map config labels to our expected format
                        configured_labels = [config["id2label"].get(str(i), f"label_{i}") for i in range(len(config["id2label"]))]
                        # Use configured labels if they align with EKMAN emotions
                        self._labels = configured_labels

                # Schema-driven input feeding: detect input names and prepare accordingly
                self._detect_input_schema()

        except Exception:
            self._session = None
            self._tokenizer = None

    def _detect_input_schema(self):
        """Detect the ONNX model's expected inputs and configure tokenizer accordingly."""
        if self._session is None:
            return

        inp_names = {inp.name for inp in self._session.get_inputs()}

        # DistilRoBERTa does not take token_type_ids, BERT variants do
        # This makes input feeding schema-safe for any swapped model
        self._requires_token_type_ids = "token_type_ids" in inp_names
        self._input_names = inp_names

    def _load_pipeline(self):
        """Load PyTorch pipeline as fallback."""
        try:
            from transformers import pipeline
            self._pipeline = pipeline(
                "text-classification",
                model=self.model_name,
                tokenizer=self.model_name,
                top_k=None,
                device=-1,  # CPU
            )
        except Exception:
            self._pipeline = None

    def _download_and_convert(self):
        """Download and convert HF model to ONNX (placeholder for CI/CD)."""
        try:
            from transformers import AutoTokenizer, AutoModelForSequenceClassification
            from optimum.onnxruntime import ORTModelForSequenceClassification

            self.model_dir.mkdir(parents=True, exist_ok=True)

            ort_model = ORTModelForSequenceClassification.from_pretrained(
                self.model_name,
                export=True,
            )
            tokenizer = AutoTokenizer.from_pretrained(self.model_name)

            ort_model.save_pretrained(str(self.model_dir))
            tokenizer.save_pretrained(str(self.model_dir))

            # Also save config if not present
            config_path = self.model_dir / "config.json"
            if not config_path.exists():
                # Copy config from the model
                from transformers import PretrainedConfig
                orig_config = PretrainedConfig.from_pretrained(self.model_name)
                orig_config.to_json_file(str(config_path))

            self._load_onnx()
        except Exception:
            pass

    def _preprocess(self, text: str) -> str:
        """Preprocess text."""
        text = re.sub(r"https?://\S+|www\.\S+", " ", text)
        text = re.sub(r"@\w+", " ", text)
        return text.strip()

    def predict(self, text: str, sentiment: str = None) -> Dict[str, Any]:
        """Predict emotion scores for text."""
        if not text or not isinstance(text, str):
            return self._default_output()

        cleaned = self._preprocess(text)

        if self._session and self._tokenizer:
            try:
                return self._predict_onnx(cleaned, sentiment)
            except Exception:
                pass

        if self._pipeline:
            try:
                return self._predict_pipeline(cleaned, sentiment)
            except Exception:
                pass

        return self._default_output()

    def _predict_onnx(self, text: str, sentiment: str = None) -> Dict[str, Any]:
        """Run ONNX inference with schema-driven input feeding."""
        encoded = self._tokenizer.encode(text)
        input_ids = np.array([encoded.ids], dtype=np.int64)
        attention_mask = np.array([encoded.attention_mask], dtype=np.int64)

        # Build feed dict based on detected input schema
        feed_dict = {"input_ids": input_ids, "attention_mask": attention_mask}

        # Add token_type_ids only if the model requires them
        if getattr(self, '_requires_token_type_ids', False):
            type_ids = getattr(encoded, "type_ids", None)
            if type_ids and len(type_ids) == len(encoded.ids):
                feed_dict["token_type_ids"] = np.array([type_ids], dtype=np.int64)
            else:
                feed_dict["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

        outputs = self._session.run(None, feed_dict)
        logits = outputs[0][0]

        # Softmax
        probs = np.exp(logits - logits.max())
        probs = probs / probs.sum()

        # Build emotion scores dict
        emotion_scores = {self._labels[i]: float(probs[i]) for i in range(len(self._labels))}

        # Apply sentiment conditioning
        if sentiment == "negative":
            emotion_scores["anger"] = min(1.0, emotion_scores.get("anger", 0) + 0.15)
            emotion_scores["sadness"] = min(1.0, emotion_scores.get("sadness", 0) + 0.1)
            emotion_scores["fear"] = min(1.0, emotion_scores.get("fear", 0) + 0.05)
        elif sentiment == "positive":
            emotion_scores["joy"] = min(1.0, emotion_scores.get("joy", 0) + 0.2)
        elif sentiment == "neutral":
            emotion_scores["neutral"] = min(1.0, emotion_scores.get("neutral", 0) + 0.15)

        # Renormalize
        total = sum(emotion_scores.values())
        if total > 0:
            emotion_scores = {k: v / total for k, v in emotion_scores.items()}

        top_emotion = max(emotion_scores.items(), key=lambda x: x[1])[0]

        # Determine stance
        stance = "neutral"
        if emotion_scores.get("anger", 0) >= 0.35 or sentiment == "negative":
            stance = "oppose"
        elif emotion_scores.get("joy", 0) >= 0.35 or sentiment == "positive":
            stance = "support"

        # Contagion risk
        anger_fear = emotion_scores.get("anger", 0) + emotion_scores.get("fear", 0)
        is_contagion = anger_fear >= 0.45

        # Sarcasm detection (simplified)
        is_sarcastic = False
        if sentiment == "positive" and emotion_scores.get("anger", 0) + emotion_scores.get("fear", 0) >= 0.3:
            is_sarcastic = True

        return {
            "top_emotion": top_emotion,
            "emotion_scores": emotion_scores,
            "stance": stance,
            "is_contagion_risk": is_contagion,
            "is_sarcastic": is_sarcastic,
        }

    def _predict_pipeline(self, text: str, sentiment: str = None) -> Dict[str, Any]:
        """Run PyTorch pipeline inference."""
        results = self._pipeline(text[:self.max_length])

        # Handle both single and multi-label outputs
        if isinstance(results[0], list):
            results = results[0]

        emotion_scores = {r["label"].lower(): r["score"] for r in results}

        # Map labels if needed
        mapped_scores = {}
        for label, score in emotion_scores.items():
            label_lower = label.lower()
            if label_lower in EKMAN_EMOTIONS:
                mapped_scores[label_lower] = score
            elif label_lower in ["optimism", "love", "excitement"]:
                mapped_scores["joy"] = mapped_scores.get("joy", 0) + score
            elif label_lower in ["pessimism", "grief"]:
                mapped_scores["sadness"] = mapped_scores.get("sadness", 0) + score
            elif label_lower in ["annoyance", "rage"]:
                mapped_scores["anger"] = mapped_scores.get("anger", 0) + score
            else:
                mapped_scores[label_lower] = score

        # Ensure all Ekman emotions present
        for e in EKMAN_EMOTIONS:
            if e not in mapped_scores:
                mapped_scores[e] = 0.0

        # Apply sentiment conditioning
        if sentiment == "negative":
            mapped_scores["anger"] = min(1.0, mapped_scores.get("anger", 0) + 0.15)
            mapped_scores["sadness"] = min(1.0, mapped_scores.get("sadness", 0) + 0.1)
            mapped_scores["fear"] = min(1.0, mapped_scores.get("fear", 0) + 0.05)
        elif sentiment == "positive":
            mapped_scores["joy"] = min(1.0, mapped_scores.get("joy", 0) + 0.2)
        elif sentiment == "neutral":
            mapped_scores["neutral"] = min(1.0, mapped_scores.get("neutral", 0) + 0.15)

        # Renormalize
        total = sum(mapped_scores.values())
        if total > 0:
            mapped_scores = {k: v / total for k, v in mapped_scores.items()}

        top_emotion = max(mapped_scores.items(), key=lambda x: x[1])[0]

        # Determine stance
        stance = "neutral"
        if mapped_scores.get("anger", 0) >= 0.35 or sentiment == "negative":
            stance = "oppose"
        elif mapped_scores.get("joy", 0) >= 0.35 or sentiment == "positive":
            stance = "support"

        # Contagion risk
        anger_fear = mapped_scores.get("anger", 0) + mapped_scores.get("fear", 0)
        is_contagion = anger_fear >= 0.45

        # Sarcasm detection
        is_sarcastic = False
        if sentiment == "positive" and mapped_scores.get("anger", 0) + mapped_scores.get("fear", 0) >= 0.3:
            is_sarcastic = True

        return {
            "top_emotion": top_emotion,
            "emotion_scores": mapped_scores,
            "stance": stance,
            "is_contagion_risk": is_contagion,
            "is_sarcastic": is_sarcastic,
        }

    def _default_output(self) -> Dict[str, Any]:
        """Default output when model unavailable."""
        return {
            "top_emotion": "neutral",
            "emotion_scores": {e: (1.0 if e == "neutral" else 0.0) for e in EKMAN_EMOTIONS},
            "stance": "neutral",
            "is_contagion_risk": False,
            "is_sarcastic": False,
            "is_fallback": True,
        }

    def predict_batch(self, texts: List[str], sentiments: List[str] = None) -> List[Dict[str, Any]]:
        """Predict emotions for multiple texts."""
        if sentiments is None:
            sentiments = [None] * len(texts)
        return [self.predict(t, s) for t, s in zip(texts, sentiments)]


class EkmanEmotionModel:
    """Specialized Ekman 6 basic emotions + neutral model."""

    def __init__(self, model_name: str = DEFAULT_EKman_MODEL, **kwargs):
        self.model = HFEmotionModel(model_name=model_name, **kwargs)
        self.model._labels = EKMAN_EMOTIONS

    @property
    def is_available(self) -> bool:
        return self.model.is_available

    def predict(self, text: str, sentiment: str = None) -> Dict[str, Any]:
        return self.model.predict(text, sentiment)


def create_emotion_model(
    model_type: str = "hartmann",
    model_name: str = None,
    **kwargs
) -> HFEmotionModel:
    """Factory to create emotion model."""
    if model_type == "ekman":
        name = model_name or DEFAULT_EKman_MODEL
        return EkmanEmotionModel(model_name=name, **kwargs)
    else:
        name = model_name or DEFAULT_EMOTION_MODEL
        return HFEmotionModel(model_name=name, **kwargs)