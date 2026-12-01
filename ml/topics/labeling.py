import re
import unicodedata
from typing import List, Dict, Any
import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

_URL_NOISE_STOP_WORDS = {'http', 'https', 'www', 'com', 'org', 'net', 'goo', 'gle', 'bit', 'ly', 'youtu', 'amp', 'utm'}
_HINDI_STOP_WORDS = {
    'है', 'हैं', 'हूँ', 'था', 'थी', 'थे', 'और', 'को', 'के', 'की', 'का',
    'से', 'में', 'पर', 'एक', 'यह', 'वह', 'लिए', 'बहुत', 'गया', 'गई',
    'हुआ', 'हुई', 'नहीं', 'रहा', 'रही', 'भी', 'कर', 'इस', 'उस', 'तो', 'ही',
    'कि', 'जो', 'अपने', 'अपनी', 'साथ', 'बाद', 'हो', 'गए', 'किया', 'करने'
}
_LABEL_STOP_WORDS = sorted(set(ENGLISH_STOP_WORDS) | _URL_NOISE_STOP_WORDS | _HINDI_STOP_WORDS)
_TOKEN_RE = re.compile(r'[a-zA-Z0-9_\u0900-\u0963\u0966-\u096F\u0971-\u097F]{3,}')


class TopicLabeler:
    """
    Extracts representative keywords and exemplar posts for topic clusters.
    Produces human-readable labels for intelligence analysts.
    """

    def __init__(self, top_k_keywords: int = 5):
        self.top_k_keywords = top_k_keywords

    def _clean_text(self, text: str) -> str:
        text = unicodedata.normalize('NFC', text or '')
        text = re.sub(r'https?://\S+|www\.\S+', ' ', text)
        text = re.sub(r'@\w+', ' ', text)
        text = re.sub(r'#(\w+)', r'\1', text)
        return re.sub(r'\s+', ' ', text).strip()

    @staticmethod
    def _format_keyword(kw: str) -> str:
        parts = []
        for token in kw.split():
            if token.isupper() or any(0x0900 <= ord(c) <= 0x097F for c in token):
                parts.append(token)
            else:
                parts.append(token.capitalize())
        return ' '.join(parts)

    def label_cluster(self, cluster_events: List[Dict[str, Any]], centroid: List[float] = None) -> Dict[str, Any]:
        """
        Generates topic keywords and exemplar post for a cluster of events.
        """
        if not cluster_events:
            return {
                "label": "Unassigned Topic",
                "keywords": [],
                "exemplar_text": "",
                "exemplar_id": None
            }

        cleaned_texts = [self._clean_text(e.get("text", "")) for e in cluster_events]

        # Extract top keywords using TF-IDF on cleaned text (preserving Devanagari matras)
        try:
            vectorizer = TfidfVectorizer(
                max_features=200,
                ngram_range=(1, 2),
                stop_words=_LABEL_STOP_WORDS,
                token_pattern=r"(?u)[a-zA-Z0-9_\u0900-\u0963\u0966-\u096F\u0971-\u097F]{3,}"
            )
            tfidf_matrix = vectorizer.fit_transform(cleaned_texts)
            feature_names = vectorizer.get_feature_names_out()
            scores = np.asarray(tfidf_matrix.sum(axis=0)).ravel()

            top_indices = scores.argsort()[::-1][:self.top_k_keywords]
            keywords = [feature_names[i] for i in top_indices if scores[i] > 0]
        except Exception:
            # Fallback simple frequency extraction on cleaned text
            words = []
            for t in cleaned_texts:
                for w in _TOKEN_RE.findall(t.lower()):
                    if w not in _LABEL_STOP_WORDS:
                        words.append(w)
            freq = {}
            for w in words:
                freq[w] = freq.get(w, 0) + 1
            sorted_words = sorted(freq.items(), key=lambda x: x[1], reverse=True)
            keywords = [w for w, _ in sorted_words[:self.top_k_keywords]]

        # Find exemplar post closest to centroid (or longest informative text as fallback)
        exemplar_event = cluster_events[0]
        if centroid is not None and "_embedding" in cluster_events[0]:
            centroid_arr = np.array(centroid)
            best_sim = -1.0
            for ev in cluster_events:
                emb = np.array(ev["_embedding"])
                sim = float(np.dot(emb, centroid_arr))
                if sim > best_sim:
                    best_sim = sim
                    exemplar_event = ev
        else:
            exemplar_event = max(cluster_events, key=lambda e: len(e.get("text", "")))

        exemplar_text = exemplar_event.get("text", "")
        exemplar_id = str(exemplar_event.get("event_id"))

        # Build clean single-line snippet for label
        primary_keywords = ", ".join(self._format_keyword(k) for k in keywords[:3])
        flat_exemplar = re.sub(r'\s+', ' ', exemplar_text).strip()
        snippet = flat_exemplar[:60] + "..." if len(flat_exemplar) > 60 else flat_exemplar
        label = f"{primary_keywords} — \"{snippet}\"" if primary_keywords else f"Topic ({len(cluster_events)} events)"

        return {
            "label": label,
            "keywords": keywords,
            "exemplar_text": exemplar_text,
            "exemplar_id": exemplar_id
        }
