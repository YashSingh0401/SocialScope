"""Sentence-Transformers embedder for semantic text embeddings."""
import re
import unicodedata
import numpy as np
from pathlib import Path
from typing import Optional, List

_ONNX_SESSION_CACHE: dict[str, tuple] = {}


class SentenceEmbedder:
    """
    Sentence-Transformers based text embedder producing L2-normalized dense vectors.
    Falls back to TF-IDF + SVD if model unavailable or network issues.
    Supports pure ONNX runtime inference for zero-dependency embedding.
    """

    def __init__(
        self,
        model_name: str = "all-MiniLM-L6-v2",
        dimension: int = 384,
        cache_dir: Optional[str] = None,
        use_onnx: bool = True,
    ):
        self.model_name = model_name
        self.dimension = dimension
        self.use_onnx = use_onnx
        self._model = None
        self._onnx_session = None
        self._tokenizer = None
        self._is_fitted = False
        self._cache_dir = Path(cache_dir) if cache_dir else None
        self._fallback_embedder = None
        self._max_len = 256  # Max sequence length for ONNX encoding
        self._pad_token_id = 0
        self._input_names = {"input_ids", "attention_mask"}
        self._load_attempted = False

    def _load_model(self):
        """Lazy load the model - try ONNX first, then PyTorch, then fallback."""
        if self._load_attempted or self._model is not None or self._onnx_session is not None:
            return
        self._load_attempted = True

        # Step 1: Try loading ONNX directly from .runtime/models/embeddings/
        if self.use_onnx:
            self._try_load_onnx_direct()

        # Step 2: Fall back to PyTorch SentenceTransformer if ONNX not available
        if self._model is None and self._onnx_session is None:
            self._try_load_pytorch()

        # Step 3: Initialize TF-IDF + SVD fallback if nothing else worked
        if self._model is None and self._onnx_session is None:
            self._init_fallback()

    def _try_load_onnx_direct(self):
        """Try loading ONNX model and tokenizer directly without sentence_transformers import."""
        try:
            import json
            import os
            import onnxruntime as ort
            from tokenizers import Tokenizer

            runtime_dir = Path(os.environ.get(
                "SOCIALSCOPE_EMBEDDINGS_MODEL_DIR",
                str(Path(__file__).resolve().parents[2] / ".runtime" / "models" / "embeddings"),
            ))
            cache_base = Path(self._cache_dir or Path.home() / ".cache" / "sentence_transformers")
            candidate_dirs = [
                runtime_dir,
                cache_base / f"{self.model_name.replace('/', '_')}_onnx",
                cache_base / "sentence-transformers_paraphrase-multilingual-MiniLM-L12-v2_onnx",
                cache_base,
            ]

            onnx_file = None
            for d in candidate_dirs:
                if not d.exists():
                    continue
                for filename in ("model.onnx", "model_quantized.onnx", "model_quint8_avx2.onnx"):
                    candidate = d / filename
                    if candidate.exists():
                        onnx_file = candidate
                        break
                if onnx_file is not None:
                    break

            if onnx_file is None:
                return

            onnx_path_used = onnx_file.parent
            tokenizer_path = onnx_path_used / "tokenizer.json"
            if not tokenizer_path.exists():
                return

            cache_key = str(onnx_file.resolve())
            if cache_key in _ONNX_SESSION_CACHE:
                (
                    self._onnx_session,
                    self._tokenizer,
                    self._input_names,
                    self._max_len,
                    self._pad_token_id,
                ) = _ONNX_SESSION_CACHE[cache_key]
                return

            config_path = onnx_path_used / "config.json"
            if config_path.exists():
                config = json.loads(config_path.read_text())
                self._pad_token_id = int(config.get("pad_token_id", 0))
                if "max_position_embeddings" in config:
                    max_pos = int(config["max_position_embeddings"])
                    # Account for special-token offset in RoBERTa/XLM-R models (pad_token_id == 1)
                    usable = max_pos - 2 if self._pad_token_id == 1 else max_pos
                    self._max_len = min(self._max_len, max(32, usable))

            options = ort.SessionOptions()
            options.intra_op_num_threads = 2
            self._onnx_session = ort.InferenceSession(
                str(onnx_file),
                sess_options=options,
                providers=["CPUExecutionProvider"],
            )
            self._input_names = {inp.name for inp in self._onnx_session.get_inputs()}

            self._tokenizer = Tokenizer.from_file(str(tokenizer_path))
            self._tokenizer.enable_truncation(max_length=self._max_len)

            _ONNX_SESSION_CACHE[cache_key] = (
                self._onnx_session,
                self._tokenizer,
                self._input_names,
                self._max_len,
                self._pad_token_id,
            )

        except Exception:
            self._onnx_session = None
            self._tokenizer = None

    def _try_load_pytorch(self):
        """Try loading PyTorch SentenceTransformer model."""
        try:
            from sentence_transformers import SentenceTransformer

            if self._cache_dir:
                self._model = SentenceTransformer(self.model_name, cache_folder=str(self._cache_dir))
            else:
                self._model = SentenceTransformer(self.model_name)

            # Try to export/load ONNX if not already loaded
            if self.use_onnx:
                self._try_export_onnx()
        except Exception:
            self._model = None
            self._onnx_session = None
            self._tokenizer = None

    def _try_export_onnx(self):
        """Attempt to export/load ONNX model for faster inference (called from PyTorch path)."""
        try:
            import onnxruntime as ort

            # Check if ONNX already exists from direct load
            if self._onnx_session is not None:
                return

            onnx_path = Path(self._cache_dir or Path.home() / ".cache" / "sentence_transformers") / f"{self.model_name.replace('/', '_')}_onnx" / "model.onnx"

            if onnx_path.exists():
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                self._onnx_session = ort.InferenceSession(
                    str(onnx_path), sess_options=options, providers=["CPUExecutionProvider"]
                )
                from tokenizers import Tokenizer
                tokenizer_path = onnx_path.parent / "tokenizer.json"
                if tokenizer_path.exists():
                    self._tokenizer = Tokenizer.from_file(str(tokenizer_path))
                    if self._tokenizer:
                        self._tokenizer.enable_truncation(max_length=self._max_len)
        except Exception:
            self._onnx_session = None
            self._tokenizer = None

    def _init_fallback(self):
        """Initialize TF-IDF + SVD fallback embedder."""
        try:
            from ml.embeddings.embedder import TextEmbedder as TFIDFEmbedder
            self._fallback_embedder = TFIDFEmbedder(dimension=self.dimension)
        except Exception:
            self._fallback_embedder = None

    def _clean(self, text: str) -> str:
        """Clean text for embedding."""
        text = unicodedata.normalize("NFC", text or "")
        text = re.sub(r"https?://\S+|www\.\S+", " ", text)
        text = re.sub(r"@\w+", " ", text)
        text = re.sub(r"#(\w+)", r"\1", text)
        return text.strip().lower()

    def _encode_onnx(self, texts: List[str]) -> np.ndarray:
        """Encode using ONNX runtime with proper token_type_ids handling."""
        if not self._onnx_session or not self._tokenizer:
            return None

        try:
            import onnxruntime as ort

            all_embeddings = []
            batch_size = 32

            for i in range(0, len(texts), batch_size):
                batch = texts[i : i + batch_size]
                encoded = [self._tokenizer.encode(t) for t in batch]

                # Get actual sequence lengths and pad to max_len
                max_len = min(self._max_len, max(len(e.ids) for e in encoded))

                # Prepare input_ids, attention_mask, and token_type_ids dynamically
                input_ids_list = []
                attention_mask_list = []
                token_type_ids_list = []
                requires_token_type_ids = "token_type_ids" in self._input_names

                for e in encoded:
                    ids = e.ids[:max_len]
                    att_mask = e.attention_mask[:max_len]
                    pad_len = max_len - len(ids)

                    input_ids_list.append(ids + [self._pad_token_id] * pad_len)
                    attention_mask_list.append(att_mask + [0] * pad_len)

                    if requires_token_type_ids:
                        t_ids = getattr(e, "type_ids", None)
                        if t_ids and len(t_ids) >= len(ids):
                            token_type_ids_list.append(t_ids[:max_len] + [0] * pad_len)
                        else:
                            token_type_ids_list.append([0] * max_len)

                input_ids = np.array(input_ids_list, dtype=np.int64)
                attention_mask = np.array(attention_mask_list, dtype=np.int64)

                feed_dict = {"input_ids": input_ids, "attention_mask": attention_mask}
                if requires_token_type_ids:
                    feed_dict["token_type_ids"] = np.array(token_type_ids_list, dtype=np.int64)

                outputs = self._onnx_session.run(None, feed_dict)
                embeddings = outputs[0]

                # Check output shape: ndim==3 means token_embeddings, ndim==2 means pre-pooled
                if embeddings.ndim == 3:
                    # Apply attention-masked mean pooling
                    mask = attention_mask[:, :, np.newaxis]
                    embeddings = np.sum(embeddings * mask, axis=1) / np.maximum(np.sum(mask, axis=1), 1e-9)
                # If ndim==2, embeddings are already pooled

                all_embeddings.append(embeddings.astype(np.float32))

            return np.vstack(all_embeddings) if all_embeddings else np.zeros((len(texts), self.dimension), dtype=np.float32)

        except Exception:
            return None

    def _encode_pytorch(self, texts: List[str]) -> np.ndarray:
        """Encode using PyTorch SentenceTransformer."""
        if not self._model:
            return None

        try:
            embeddings = self._model.encode(
                texts,
                batch_size=32,
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=True,
            )
            return embeddings.astype(np.float32)
        except Exception:
            return None

    def fit_transform(self, texts: List[str]) -> np.ndarray:
        """Fit and transform texts to embeddings."""
        self._load_model()
        cleaned = [self._clean(t) for t in texts]

        if not cleaned or all(len(t) == 0 for t in cleaned):
            self._is_fitted = False
            return np.zeros((len(texts), self.dimension), dtype=np.float32)

        # Try ONNX first, then PyTorch, then fallback
        embeddings = None

        if self._onnx_session:
            embeddings = self._encode_onnx(cleaned)

        if embeddings is None and self._model:
            embeddings = self._encode_pytorch(cleaned)

        if embeddings is None and self._fallback_embedder:
            embeddings = self._fallback_embedder.fit_transform(cleaned)

        if embeddings is None:
            self._is_fitted = False
            return np.zeros((len(texts), self.dimension), dtype=np.float32)

        # L2 normalize (ONNX already produces normalized embeddings if config says so, but ensure anyway)
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms = np.maximum(norms, 1e-9)
        embeddings = (embeddings / norms).astype(np.float32)

        self._is_fitted = True
        return embeddings

    def transform(self, texts: List[str]) -> np.ndarray:
        """Transform texts to embeddings (requires fit first)."""
        if not self._is_fitted:
            return self.fit_transform(texts)
        # Cache the tokenizer max_len state and just encode
        # Re-fit for simplicity; could cache vectorizer
        return self.fit_transform(texts)


def create_embedder(
    backend: str = "auto",
    dimension: int = 384,
    model_name: Optional[str] = None,
    cache_dir: Optional[str] = None,
):
    """
    Factory function to create embedder with specified backend.

    Args:
        backend: "sentence_transformers", "tfidf_svd", or "auto" (default from env)
        dimension: Target embedding dimension
        model_name: Model name for sentence transformers
        cache_dir: Cache directory for models

    Returns:
        Embedder instance with fit_transform/transform methods
    """
    if backend == "tfidf_svd":
        from ml.embeddings.embedder import TextEmbedder
        return TextEmbedder(dimension=dimension)

    if backend == "sentence_transformers":
        name = model_name or "all-MiniLM-L6-v2"
        return SentenceEmbedder(model_name=name, dimension=dimension, cache_dir=cache_dir)

    # Auto: try sentence transformers (with ONNX), fallback to TF-IDF
    try:
        import sentence_transformers  # noqa: F401
        name = model_name or "all-MiniLM-L6-v2"
        return SentenceEmbedder(model_name=name, dimension=dimension, cache_dir=cache_dir)
    except ImportError:
        from ml.embeddings.embedder import TextEmbedder
        return TextEmbedder(dimension=dimension)