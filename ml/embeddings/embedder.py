"""Text embedders with configurable backends."""
import os
import re
import unicodedata
import numpy as np
from pathlib import Path
from typing import Optional, List
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.preprocessing import normalize


_HINDI_STOP_WORDS = {
    'है', 'हैं', 'हूँ', 'था', 'थी', 'थे', 'और', 'को', 'के', 'की', 'का',
    'से', 'में', 'पर', 'एक', 'यह', 'वह', 'लिए', 'बहुत', 'गया', 'गई',
    'हुआ', 'हुई', 'नहीं', 'रहा', 'रही', 'भी', 'कर', 'इस', 'उस', 'तो', 'ही',
    'कि', 'जो', 'अपने', 'अपनी', 'साथ', 'बाद', 'हो', 'गए', 'किया', 'करने'
}

_STOP_WORDS = sorted(set(ENGLISH_STOP_WORDS) | _HINDI_STOP_WORDS)


class TextEmbedder:
    """
    Lightweight, deterministic text embedder producing L2-normalized dense vectors.
    Provides reliable, zero-network-dependency embeddings for semantic clustering.
    """

    def __init__(self, dimension: int = 64):
        self.dimension = dimension
        self.vectorizer = TfidfVectorizer(
            max_features=5000,
            ngram_range=(1, 2),
            stop_words=_STOP_WORDS,
            token_pattern=r'(?u)[a-zA-Z0-9_\u0900-\u0963\u0966-\u096F\u0971-\u097F]{2,}'
        )
        self.svd = None
        self._is_fitted = False
        self._use_svd = False

    def _clean(self, text: str) -> str:
        text = unicodedata.normalize('NFC', text or '')
        text = re.sub(r'https?://\S+|www\.\S+', ' ', text)
        text = re.sub(r'@\w+', ' ', text)
        text = re.sub(r'#(\w+)', r'\1', text)
        return text.strip().lower()

    def _pad_and_normalize(self, matrix: np.ndarray) -> np.ndarray:
        if matrix.shape[1] < self.dimension:
            matrix = np.pad(matrix, ((0, 0), (0, self.dimension - matrix.shape[1])))
        elif matrix.shape[1] > self.dimension:
            matrix = matrix[:, :self.dimension]
        return normalize(matrix, norm='l2', axis=1).astype(np.float32)

    def fit_transform(self, texts: list[str]) -> np.ndarray:
        cleaned = [self._clean(t) for t in texts]
        if not cleaned or all(len(t) == 0 for t in cleaned):
            self._is_fitted = False
            self._use_svd = False
            return np.zeros((len(texts), self.dimension), dtype=np.float32)

        try:
            tfidf = self.vectorizer.fit_transform(cleaned)
        except ValueError:
            self._is_fitted = False
            self._use_svd = False
            return np.zeros((len(texts), self.dimension), dtype=np.float32)

        n_samples, n_features = tfidf.shape
        if n_samples < 2 or n_features < 2:
            self.svd = None
            self._use_svd = False
            self._is_fitted = True
            return self._pad_and_normalize(tfidf.toarray())

        n_components = min(self.dimension, n_samples - 1, n_features - 1)
        if n_components < 1:
            self.svd = None
            self._use_svd = False
            self._is_fitted = True
            return self._pad_and_normalize(tfidf.toarray())

        self.svd = TruncatedSVD(n_components=n_components, random_state=42)
        reduced = self.svd.fit_transform(tfidf)
        self._use_svd = True
        self._is_fitted = True
        return self._pad_and_normalize(reduced)

    def transform(self, texts: list[str]) -> np.ndarray:
        if not self._is_fitted:
            return self.fit_transform(texts)
        cleaned = [self._clean(t) for t in texts]
        if not cleaned or all(len(t) == 0 for t in cleaned):
            return np.zeros((len(texts), self.dimension), dtype=np.float32)

        tfidf = self.vectorizer.transform(cleaned)
        if self._use_svd and self.svd is not None:
            reduced = self.svd.transform(tfidf)
        else:
            reduced = tfidf.toarray()

        return self._pad_and_normalize(reduced)


def get_embedder(
    backend: str = None,
    dimension: int = None,
    model_name: str = None,
    cache_dir: str = None,
):
    """
    Factory function to create embedder with specified backend.

    Args:
        backend: "sentence_transformers", "tfidf_svd", or "auto" (default from env)
        dimension: Target embedding dimension (default: 384 for SBERT, 64 for TF-IDF)
        model_name: Model name for sentence transformers
        cache_dir: Cache directory for models

    Returns:
        Embedder instance with fit_transform/transform methods
    """
    backend = backend or os.environ.get("SOCIALSCOPE_EMBEDDER_BACKEND", "auto")

    if backend == "tfidf_svd":
        dim = dimension or 64
        return TextEmbedder(dimension=dim)

    if backend == "sentence_transformers":
        from ml.embeddings.sentence_embedder import SentenceEmbedder
        dim = dimension or 384
        name = model_name or "all-MiniLM-L6-v2"
        return SentenceEmbedder(model_name=name, dimension=dim, cache_dir=cache_dir)

    # Auto: try ONNX embeddings on disk first, then sentence_transformers, fallback to TF-IDF
    import json
    from pathlib import Path

    runtime_embeddings = Path(os.environ.get(
        "SOCIALSCOPE_EMBEDDINGS_MODEL_DIR",
        str(Path(__file__).resolve().parents[2] / ".runtime" / "models" / "embeddings"),
    ))
    onnx_available = (
        runtime_embeddings.exists()
        and any(runtime_embeddings.glob("*.onnx"))
        and (runtime_embeddings / "tokenizer.json").exists()
    )

    if onnx_available:
        from ml.embeddings.sentence_embedder import SentenceEmbedder
        dim = dimension or 384
        name = model_name
        if not name:
            manifest_path = runtime_embeddings / "manifest.json"
            if manifest_path.exists():
                try:
                    name = json.loads(manifest_path.read_text()).get("model_id")
                except Exception:
                    name = None
            name = name or "paraphrase-multilingual-MiniLM-L12-v2"
        return SentenceEmbedder(model_name=name, dimension=dim, cache_dir=cache_dir)

    try:
        import sentence_transformers  # noqa: F401
        from ml.embeddings.sentence_embedder import SentenceEmbedder
        dim = dimension or 384
        name = model_name or "all-MiniLM-L6-v2"
        return SentenceEmbedder(model_name=name, dimension=dim, cache_dir=cache_dir)
    except ImportError:
        dim = dimension or 64
        return TextEmbedder(dimension=dim)