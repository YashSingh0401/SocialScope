"""ONNX multilingual Named Entity Recognition model wrapper (no PyTorch required)."""
import json
import logging
import os
import unicodedata
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_NER_MODEL = "Xenova/bert-base-multilingual-cased-ner-hrl"
MODEL_DIR = Path(os.environ.get(
    "SOCIALSCOPE_NER_MODEL_DIR",
    str(Path(__file__).resolve().parents[2] / ".runtime" / "models" / "ner"),
))

_TAG_TO_ENTITY_LABEL = {
    "PER": "PERSON",
    "PERSON": "PERSON",
    "ORG": "ORGANIZATION",
    "ORGANIZATION": "ORGANIZATION",
    "LOC": "LOCATION",
    "LOCATION": "LOCATION",
}

_NER_SESSION_CACHE: dict[str, tuple] = {}


class ONNXNERModel:
    """Runs quantized multilingual BERT NER via ONNX Runtime + HuggingFace tokenizers."""

    def __init__(
        self,
        model_dir: Optional[str | Path] = None,
        confidence_threshold: float = 0.75,
        max_length: int = 256,
        use_onnx: bool = True,
    ):
        self.model_dir = Path(model_dir) if model_dir else MODEL_DIR
        self.confidence_threshold = confidence_threshold
        self.max_length = max_length
        self.use_onnx = use_onnx
        self._session = None
        self._tokenizer = None
        self._id2label: Dict[int, str] = {}
        self._input_names: set[str] = set()
        if self.use_onnx:
            self._load_model()

    @property
    def is_available(self) -> bool:
        return bool(self._session is not None and self._tokenizer is not None)

    def _load_model(self):
        try:
            import onnxruntime as ort
            from tokenizers import Tokenizer

            onnx_file = None
            for name in ("model_quantized.onnx", "model_int8.onnx", "model.onnx"):
                cand = self.model_dir / name
                if cand.exists():
                    onnx_file = cand
                    break

            tokenizer_path = self.model_dir / "tokenizer.json"
            config_path = self.model_dir / "config.json"
            if onnx_file is None or not tokenizer_path.exists():
                return

            cache_key = str(onnx_file.resolve())
            if cache_key in _NER_SESSION_CACHE:
                self._session, self._tokenizer, self._id2label, self._input_names = _NER_SESSION_CACHE[cache_key]
                return

            options = ort.SessionOptions()
            options.intra_op_num_threads = 2
            session = ort.InferenceSession(
                str(onnx_file),
                sess_options=options,
                providers=["CPUExecutionProvider"],
            )
            input_names = {inp.name for inp in session.get_inputs()}

            tokenizer = Tokenizer.from_file(str(tokenizer_path))
            tokenizer.enable_truncation(max_length=self.max_length)

            id2label: Dict[int, str] = {}
            if config_path.exists():
                cfg = json.loads(config_path.read_text(encoding="utf-8"))
                id2label = {int(k): v for k, v in cfg.get("id2label", {}).items()}

            self._session = session
            self._tokenizer = tokenizer
            self._id2label = id2label
            self._input_names = input_names
            _NER_SESSION_CACHE[cache_key] = (session, tokenizer, id2label, input_names)
        except Exception as exc:
            logger.warning("Failed to load ONNX NER model: %s", exc)
            self._session = None
            self._tokenizer = None

    def extract(self, text: str) -> List[Dict]:
        """Extract PER/ORG/LOC spans with character offsets and confidence scores."""
        if not self.is_available or not text or not isinstance(text, str):
            return []

        try:
            enc = self._tokenizer.encode(text)
            if not enc.ids:
                return []

            input_ids = np.array([enc.ids], dtype=np.int64)
            attention_mask = np.array([enc.attention_mask], dtype=np.int64)
            feed = {"input_ids": input_ids, "attention_mask": attention_mask}
            if "token_type_ids" in self._input_names:
                type_ids = getattr(enc, "type_ids", None)
                if type_ids and len(type_ids) == len(enc.ids):
                    feed["token_type_ids"] = np.array([type_ids], dtype=np.int64)
                else:
                    feed["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

            logits = self._session.run(None, feed)[0][0]
            exp = np.exp(logits - logits.max(axis=-1, keepdims=True))
            probs = exp / exp.sum(axis=-1, keepdims=True)

            raw_spans: List[List] = []
            cur: Optional[List] = None

            for idx, (start, end) in enumerate(enc.offsets):
                if start == 0 and end == 0:
                    if cur is not None:
                        raw_spans.append(cur)
                        cur = None
                    continue

                label_id = int(np.argmax(probs[idx]))
                conf = float(probs[idx, label_id])
                tag = self._id2label.get(label_id, "O")

                if tag == "O" or conf < 0.5:
                    if cur is not None:
                        raw_spans.append(cur)
                        cur = None
                    continue

                prefix, kind = (tag.split("-", 1) if "-" in tag else ("B", tag))
                mapped_label = _TAG_TO_ENTITY_LABEL.get(kind)
                if mapped_label is None:
                    if cur is not None:
                        raw_spans.append(cur)
                        cur = None
                    continue

                if prefix == "I" and cur is not None and cur[2] == mapped_label and start <= cur[1] + 1:
                    cur[1] = end
                    cur[3].append(conf)
                elif cur is not None and start == cur[1] and cur[2] == mapped_label:
                    cur[1] = end
                    cur[3].append(conf)
                else:
                    if cur is not None:
                        raw_spans.append(cur)
                    cur = [start, end, mapped_label, [conf]]

            if cur is not None:
                raw_spans.append(cur)

            results: List[Dict] = []
            for start, end, label, confs in raw_spans:
                # Expand trailing Unicode combining marks / Devanagari matras if split across subwords
                while end < len(text) and (
                    unicodedata.combining(text[end])
                    or 0x093E <= ord(text[end]) <= 0x094D
                    or 0x0901 <= ord(text[end]) <= 0x0903
                ):
                    end += 1

                span_text = text[start:end].strip()
                avg_conf = sum(confs) / len(confs)
                if avg_conf < self.confidence_threshold:
                    continue
                if len(span_text) < 2 or not any(c.isalpha() for c in span_text):
                    continue
                results.append({
                    "text": span_text,
                    "label": label,
                    "start": start,
                    "end": end,
                })
            return results
        except Exception as exc:
            logger.warning("ONNX NER inference failed: %s", exc)
            return []
