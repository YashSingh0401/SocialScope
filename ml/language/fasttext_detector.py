"""FastText-based language detector with extended language support."""
import re
import unicodedata
from pathlib import Path
from typing import Optional, Dict, List
from functools import lru_cache


_FASTTEXT_MODEL_URL = "https://dl.fbaipublicfiles.com/fasttext/supervised-models/lid.176.bin"
_DEFAULT_MODEL_PATH = Path.home() / ".cache" / "fasttext" / "lid.176.bin"

_EXTENDED_LANGUAGES = {
    'af', 'am', 'ar', 'az', 'be', 'bg', 'bn', 'bs', 'ca', 'cs', 'cy', 'da',
    'de', 'el', 'en', 'eo', 'es', 'et', 'eu', 'fa', 'fi', 'fr', 'fy', 'ga',
    'gd', 'gl', 'gu', 'ha', 'he', 'hi', 'hr', 'ht', 'hu', 'hy', 'id', 'is',
    'it', 'ja', 'jv', 'ka', 'kk', 'km', 'kn', 'ko', 'ku', 'ky', 'la', 'lb',
    'lo', 'lt', 'lv', 'mg', 'mk', 'ml', 'mn', 'mr', 'ms', 'mt', 'my', 'ne',
    'nl', 'nn', 'no', 'oc', 'or', 'pa', 'pl', 'ps', 'pt', 'qu', 'ro', 'ru',
    'rw', 'sa', 'sd', 'si', 'sk', 'sl', 'sn', 'so', 'sq', 'sr', 'ss', 'st',
    'su', 'sv', 'sw', 'ta', 'te', 'tg', 'th', 'tk', 'tl', 'tr', 'tt', 'ug',
    'uk', 'ur', 'uz', 'vi', 'xh', 'yi', 'yo', 'zh', 'zu'
}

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

_STRONG_HINGLISH_MARKERS = {
    'hai', 'hain', 'hoon', 'hun', 'tha', 'thi', 'nahi', 'nahin', 'yeh', 'woh',
    'bhai', 'yaar', 'dost', 'aaj', 'kal', 'abhi', 'bahut', 'bohot', 'bhut',
    'bilkul', 'bekar', 'bakwas', 'acchi', 'accha', 'achha', 'bura', 'mast',
    'sahi', 'galat', 'kya', 'kyu', 'kyun', 'kaise', 'kaha', 'kahan', 'kab',
    'kaun', 'kitna', 'raha', 'rahe', 'rahi', 'rha', 'rhi', 'rhe', 'gaya',
    'gayi', 'gaye', 'gya', 'gyi', 'karo', 'karna', 'karta', 'karti', 'karte',
    'kr', 'krte', 'kiya', 'hoga', 'hogi', 'honge', 'hua', 'hui', 'huye',
    'liye', 'mujhe', 'mujh', 'tujh', 'tera', 'teri', 'mera', 'meri', 'mere',
    'humara', 'hamara', 'aapka', 'aapki', 'apna', 'apni', 'apne', 'kuch',
    'koi', 'lekin', 'magar', 'kyunki', 'matlab', 'samajh', 'batao', 'dekho',
    'suno', 'chalo', 'bheed', 'paisa', 'paise', 'desh', 'logon', 'wala',
    'wali', 'wale', 'zyada', 'jyada', 'bhi', 'toh', 'aur', 'aaya', 'aayi',
    'aaye', 'maza', 'mazaa', 'khabar', 'sab', 'tum', 'aap',
}

_WEAK_HINGLISH_MARKERS = {
    'mein', 'ke', 'ki', 'ka', 'ko', 'se', 'par', 'kar', 'ye', 'wo', 'jo', 'hum',
}

_HINGLISH_MARKERS = _STRONG_HINGLISH_MARKERS | _WEAK_HINGLISH_MARKERS

_TOKEN_RE = re.compile(r'[a-zA-Z0-9_\u0900-\u0963\u0966-\u096F\u0971-\u097F]+')


def detect_hinglish_score(text: str, alpha_chars: Optional[List[str]] = None) -> Optional[float]:
    """Return a heuristic confidence score if Latin-script text contains strong Romanized Hindi evidence."""
    if not text:
        return None
    if alpha_chars is None:
        alpha_chars = [c for c in text if c.isalpha()]
    if not alpha_chars:
        return None

    latin_ratio = sum(1 for c in alpha_chars if ('a' <= c.lower() <= 'z')) / len(alpha_chars)
    if latin_ratio < 0.7:
        return None

    tokens = _TOKEN_RE.findall(text.lower())
    if not tokens:
        return None
    token_set = set(tokens)
    strong_hits = token_set.intersection(_STRONG_HINGLISH_MARKERS)
    if not strong_hits:
        return None

    weak_hits = token_set.intersection(_WEAK_HINGLISH_MARKERS)
    total_hits = len(strong_hits) + len(weak_hits)
    hit_ratio = total_hits / max(1, len(tokens))
    # Require >= 3 strong Hinglish markers, or 2 strong markers forming a meaningful fraction (>= 30%)
    if len(strong_hits) >= 3 or (len(strong_hits) >= 2 and hit_ratio >= 0.30) or (len(strong_hits) >= 1 and total_hits >= 3 and hit_ratio >= 0.30):
        return round(min(0.95, 0.65 + 0.07 * len(strong_hits) + 0.04 * len(weak_hits)), 4)
    return None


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


class FastTextLanguageDetector:
    """FastText-based language identification with fallback support."""

    def __init__(self, model_path: Optional[str] = None, confidence_threshold: float = 0.5):
        self.model_path = Path(model_path) if model_path else _DEFAULT_MODEL_PATH
        self.confidence_threshold = confidence_threshold
        self._model = None
        self._load_model()

    def _load_model(self):
        """Load FastText language identification model."""
        try:
            import fasttext
            if self.model_path.exists():
                self._model = fasttext.load_model(str(self.model_path))
            else:
                self._model = None
        except Exception:
            self._model = None

    @staticmethod
    def download_model(target_path: Optional[str] = None) -> bool:
        """Download FastText language model if not present."""
        try:
            import urllib.request
            path = Path(target_path) if target_path else _DEFAULT_MODEL_PATH
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                urllib.request.urlretrieve(_FASTTEXT_MODEL_URL, str(path))
            return path.exists()
        except Exception:
            return False

    def detect(self, text: str) -> Dict:
        """Detect language using FastText."""
        if not text or not isinstance(text, str):
            return {'language': 'und', 'language_score': None, 'language_status': 'insufficient_text'}

        text = unicodedata.normalize('NFC', text)
        text = re.sub(r'https?://\S+|www\.\S+|@\w+', ' ', text)

        alpha_chars = [c for c in text if c.isalpha()]
        if len(alpha_chars) < 10:
            return {'language': 'und', 'language_score': None, 'language_status': 'insufficient_text'}

        sample = text[:10000]

        if self._model:
            try:
                predictions = self._model.predict(sample, k=3)
                labels = [label.replace('__label__', '') for label in predictions[0]]
                scores = [float(score) for score in predictions[1]]

                for lang, score in zip(labels, scores):
                    if lang in _EXTENDED_LANGUAGES and score >= self.confidence_threshold:
                        return {
                            'language': lang,
                            'language_score': score,
                            'language_status': 'detected'
                        }

                if labels and labels[0] in _EXTENDED_LANGUAGES:
                    return {
                        'language': labels[0],
                        'language_score': scores[0],
                        'language_status': 'detected'
                    }
            except Exception:
                pass

        return {'language': 'und', 'language_score': None, 'language_status': 'unsupported'}

    def detect_with_fallback(self, text: str, fallback_detector=None) -> Dict:
        """Detect with fallback to another detector."""
        result = self.detect(text)
        if result['language_status'] == 'detected':
            return result
        if fallback_detector:
            return fallback_detector(text)
        return result


def create_fasttext_detector(
    model_path: Optional[str] = None,
    confidence_threshold: float = 0.5,
    auto_download: bool = True
) -> Optional[FastTextLanguageDetector]:
    """Factory to create FastText detector with optional auto-download."""
    try:
        detector = FastTextLanguageDetector(model_path=model_path, confidence_threshold=confidence_threshold)
        if detector._model is None and auto_download:
            if FastTextLanguageDetector.download_model(model_path):
                detector._load_model()
        return detector
    except Exception:
        return None