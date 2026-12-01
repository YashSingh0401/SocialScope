import re
import unicodedata
from functools import lru_cache
from langid.langid import LanguageIdentifier, model

_HINDI_MARKERS = {
    'है', 'हैं', 'हूँ', 'था', 'थी', 'थे', 'में', 'के', 'की', 'का',
    'को', 'से', 'पर', 'और', 'नहीं', 'यह', 'वह', 'बहुत', 'लिए',
    'आपकी', 'आपने', 'किया', 'करना', 'होगा', 'होगी', 'हुई', 'हुआ',
    'मुझे', 'मेरा', 'मेरी', 'हमारा', 'गया', 'गई', 'इस', 'उस'
}

_MARATHI_MARKERS = {
    'आहे', 'आहेत', 'नाही', 'तुम्ही', 'तुमच्या', 'माझ्या', 'साठी',
    'मध्ये', 'केले', 'झाले', 'आणि', 'खूप', 'मदतीबद्दल'
}

_TOKEN_RE = re.compile(r'[a-zA-Z0-9_\u0900-\u0963\u0966-\u096F\u0971-\u097F]+')


@lru_cache(maxsize=1)
def identifier():
    return LanguageIdentifier.from_modelstring(model, norm_probs=True)


_HINGLISH_MARKERS = {
    'hai', 'hain', 'hoon', 'tha', 'thi', 'the', 'mein', 'ke', 'ki', 'ka',
    'ko', 'se', 'par', 'aur', 'nahi', 'nahin', 'yeh', 'woh', 'bohot', 'bhut',
    'liye', 'yaar', 'bakwas', 'acchi', 'achha', 'kar', 'raha', 'rha', 'gaya', 'gya',
    'mujh', 'tujh', 'mera', 'tera', 'humara', 'aapka', 'kya', 'kyu', 'kyun', 'thi',
    'rhi', 'rha', 'kr', 'krte', 'karo', 'rahe'
}


def _is_devanagari(char: str) -> bool:
    code = ord(char)
    return 0x0900 <= code <= 0x097F


def _is_arabic(char: str) -> bool:
    code = ord(char)
    return 0x0600 <= code <= 0x06FF


def _apply_hinglish_normalization(text: str) -> str:
    hinglish_map = {
        'a': 'आ', 'b': 'ब', 'c': 'च', 'd': 'द', 'e': 'ए', 'f': 'फ',
        'g': 'ग', 'h': 'ह', 'i': 'ई', 'j': 'ज', 'k': 'क', 'l': 'ल',
        'm': 'म', 'n': 'न', 'o': 'ओ', 'p': 'प', 'q': 'क', 'r': 'र',
        's': 'स', 't': 'त', 'u': 'उ', 'v': 'व', 'w': 'व', 'x': 'एक्स',
        'y': 'य', 'z': 'जेड'
    }
    hinglish_pattern = re.compile(r'[a-zA-Z]')
    return hinglish_pattern.sub(lambda m: hinglish_map.get(m.group().lower(), m.group()), text)


def detect(text):
    if not text or not isinstance(text, str):
        return {'language': 'und', 'language_score': None, 'language_status': 'insufficient_text'}

    text = unicodedata.normalize('NFC', text)
    original_text = text
    text = re.sub(r'https?://\S+|www\.\S+|@\w+', ' ', text)

    alpha_chars = [c for c in text if c.isalpha()]
    if len(alpha_chars) < 10:
        return {'language': 'und', 'language_score': None, 'language_status': 'insufficient_text'}

    sample = text[:10000]
    ident = identifier()
    language, score = ident.classify(sample)
    score = float(score)

    # 1. High confidence non-English or very high confidence English
    if (language != 'en' and score >= 0.8) or (language == 'en' and score >= 0.99):
        # Even if high confidence English, check if it's actually Hinglish
        tokens = set(_TOKEN_RE.findall(sample.lower()))
        if len(tokens.intersection(_HINGLISH_MARKERS)) >= 2:
            # Looks like Hinglish despite langid score
            norm_sample = _apply_hinglish_normalization(sample)
            norm_lang, norm_score = ident.classify(norm_sample)
            if norm_lang == 'hi' and float(norm_score) > 0.5:
                return {'language': 'hi', 'language_score': float(norm_score), 'language_status': 'detected'}

        return {'language': language, 'language_score': score, 'language_status': 'detected'}

    # 2. Check for Hinglish markers in low confidence or English detections
    tokens = set(_TOKEN_RE.findall(sample.lower()))
    hinglish_hits = tokens.intersection(_HINGLISH_MARKERS)

    if hinglish_hits:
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

    # Conservative Arabic-script fallback when langid already prefers Arabic
    arabic_ratio = sum(1 for c in alpha_chars if _is_arabic(c)) / len(alpha_chars)
    if arabic_ratio >= 0.7 and language == 'ar' and score >= 0.5:
        return {'language': 'ar', 'language_score': score, 'language_status': 'detected'}

    # These are normalized model scores, not calibrated correctness probabilities.
    return {'language': 'und', 'language_score': score, 'language_status': 'uncertain'}

