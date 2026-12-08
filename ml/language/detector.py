"""Language detection with FastText primary and langid fallback."""
import os
import re
import unicodedata
from functools import lru_cache
from langid.langid import LanguageIdentifier, model

from ml.language.fasttext_detector import (
    create_fasttext_detector,
    detect_hinglish_score,
    _HINGLISH_MARKERS,
    _HINDI_MARKERS,
    _MARATHI_MARKERS,
    _TOKEN_RE,
    _is_devanagari,
    _is_arabic,
    _apply_hinglish_normalization,
)

_FASTTEXT_DETECTOR = None


def _get_fasttext_detector():
    """Lazy-load FastText detector."""
    global _FASTTEXT_DETECTOR
    if _FASTTEXT_DETECTOR is None:
        model_path = os.environ.get("SOCIALSCOPE_FASTTEXT_MODEL_PATH")
        confidence = float(os.environ.get("SOCIALSCOPE_FASTTEXT_CONFIDENCE", "0.5"))
        auto_download = os.environ.get("SOCIALSCOPE_FASTTEXT_AUTO_DOWNLOAD", "true").lower() == "true"
        _FASTTEXT_DETECTOR = create_fasttext_detector(
            model_path=model_path,
            confidence_threshold=confidence,
            auto_download=auto_download
        )
    return _FASTTEXT_DETECTOR


@lru_cache(maxsize=1)
def _langid_identifier():
    return LanguageIdentifier.from_modelstring(model, norm_probs=True)


def detect(text):
    """Detect language using FastText primary with langid fallback."""
    if not text or not isinstance(text, str):
        return {'language': 'und', 'language_score': None, 'language_status': 'insufficient_text'}

    text = unicodedata.normalize('NFC', text)
    text = re.sub(r'https?://\S+|www\.\S+|@\w+', ' ', text)

    alpha_chars = [c for c in text if c.isalpha()]
    if len(alpha_chars) < 10:
        return {'language': 'und', 'language_score': None, 'language_status': 'insufficient_text'}

    sample = text[:10000]
    hinglish_score = detect_hinglish_score(sample, alpha_chars)

    # Check Romanized Hindi / Hinglish early when strong marker evidence exists
    if hinglish_score is not None:
        return {'language': 'hi', 'language_score': hinglish_score, 'language_status': 'detected'}

    # Try FastText first
    ft_detector = _get_fasttext_detector()
    if ft_detector and ft_detector._model:
        ft_result = ft_detector.detect(sample)
        if ft_result['language_status'] == 'detected':
            return ft_result

    # Fallback to langid with enhanced logic
    ident = _langid_identifier()
    language, score = ident.classify(sample)
    score = float(score)

    # 1. High confidence non-English or very high confidence English
    if (language != 'en' and score >= 0.8) or (language == 'en' and score >= 0.99):
        return {'language': language, 'language_score': score, 'language_status': 'detected'}

    # 2. Check for borderline Hinglish via transliteration normalization if a single marker matched
    tokens = set(_TOKEN_RE.findall(sample.lower()))
    if tokens.intersection(_HINGLISH_MARKERS):
        norm_sample = _apply_hinglish_normalization(sample)
        norm_lang, norm_score = ident.classify(norm_sample)
        if norm_lang == 'hi' and float(norm_score) > 0.4:
            return {'language': 'hi', 'language_score': float(norm_score), 'language_status': 'detected'}

    # 3. Unicode script fallback for uncertain Devanagari detections
    devanagari_ratio = sum(1 for c in alpha_chars if _is_devanagari(c)) / len(alpha_chars)
    if devanagari_ratio >= 0.7:
        ranked = dict(ident.rank(sample))
        hi_score = float(ranked.get('hi', 0.0))
        hi_hits = len(tokens.intersection(_HINDI_MARKERS))
        mr_hits = len(tokens.intersection(_MARATHI_MARKERS))

        if language == 'hi' or (hi_score >= 0.25 and mr_hits == 0) or (hi_hits > mr_hits):
            return {
                'language': 'hi',
                'language_score': hi_score if hi_score > 0.0 else score,
                'language_status': 'detected',
            }

    # 4. Conservative Arabic-script fallback when langid already prefers Arabic
    arabic_ratio = sum(1 for c in alpha_chars if _is_arabic(c)) / len(alpha_chars)
    if arabic_ratio >= 0.7 and language == 'ar' and score >= 0.5:
        return {'language': 'ar', 'language_score': score, 'language_status': 'detected'}

    # These are normalized model scores, not calibrated correctness probabilities.
    return {'language': 'und', 'language_score': score, 'language_status': 'uncertain'}


# Export for backward compatibility
_HINGLISH_MARKERS = _HINGLISH_MARKERS
_HINDI_MARKERS = _HINDI_MARKERS
_MARATHI_MARKERS = _MARATHI_MARKERS
_TOKEN_RE = _TOKEN_RE
_is_devanagari = _is_devanagari
_is_arabic = _is_arabic
_apply_hinglish_normalization = _apply_hinglish_normalization