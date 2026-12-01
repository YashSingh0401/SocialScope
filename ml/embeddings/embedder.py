import re
import unicodedata
import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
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
        self.svd = TruncatedSVD(n_components=self.dimension, random_state=42)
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

        if n_features < self.dimension or n_samples < 2 or n_features < 2:
            self._use_svd = False
            self._is_fitted = True
            return self._pad_and_normalize(tfidf.toarray())

        self.svd.n_components = min(self.dimension, n_features - 1, n_samples)
        reduced = self.svd.fit_transform(tfidf)
        self._use_svd = True
        self._is_fitted = True
        return self._pad_and_normalize(reduced)

    def transform(self, texts: list[str]) -> np.ndarray:
        if not self._is_fitted:
            return self.fit_transform(texts)
        cleaned = [self._clean(t) for t in texts]
        tfidf = self.vectorizer.transform(cleaned)
        if self._use_svd:
            reduced = self.svd.transform(tfidf)
            return self._pad_and_normalize(reduced)
        return self._pad_and_normalize(tfidf.toarray())
