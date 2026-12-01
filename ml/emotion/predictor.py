"""Emotion and stance predictor conditioned on linguistic sentiment."""
import re
import unicodedata
from ml.emotion.labels import EMOTION_LABELS, EMOTION_LEXICON, HIGH_CONTAGION_TERMS

_NEGATORS = {'not', 'no', 'never', "n't", 'dont', "don't", 'isnt', "isn't", 'नहीं', 'मत', 'ना'}

_SARCASM_MARKERS = {
    'wow', 'great', 'fantastic', 'perfect', 'awesome', 'amazing', 'beautiful',
    'love', 'loving', 'oh', 'literally', 'sure', 'of course', 'obviously',
    'clearly', 'as if', 'right', 'surely'
}

_SARCASM_PATTERNS = [
    r'oh\s+(f|great|wonderful|amazing|fantastic)',
    r'yeah\s+right',
    r'just\s+what\s+i\s+needed',
    r'thanks\s+for',
    r'\!\s+(great|excellent|perfect)',
    r'yeah\s+no\s+right',
    r'absolutely\s+not',
]


class EmotionPredictor:
    """Estimates fine-grained emotion vectors and stance from textual content."""

    def __init__(self):
        # Preserve Devanagari matras/virama/nukta inside tokens while excluding danda punctuation
        self._token_re = re.compile(r"[a-zA-Z0-9_'\u0900-\u0963\u0966-\u096F\u0971-\u097F]+", re.UNICODE)

    def predict(self, text: str, sentiment: str = None) -> dict:
        """Computes emotion scores and flags high-contagion threats (e.g. panic/anger spikes)."""
        if not text or not isinstance(text, str):
            return {
                'top_emotion': 'neutral',
                'emotion_scores': {e: (1.0 if e == 'neutral' else 0.0) for e in EMOTION_LABELS},
                'stance': 'neutral',
                'is_contagion_risk': False
            }

        cleaned = unicodedata.normalize('NFC', text.lower())
        cleaned = re.sub(r'https?://\S+|www\.\S+|@\w+', ' ', cleaned)
        raw_tokens = self._token_re.findall(cleaned)

        # Filter out negated positive/affective matches in immediate 1-token window
        active_tokens = set()
        for idx, tok in enumerate(raw_tokens):
            if idx > 0 and raw_tokens[idx - 1] in _NEGATORS:
                continue
            active_tokens.add(tok)

        # Raw counts per emotion
        counts = {e: 0.0 for e in EMOTION_LABELS}
        counts['neutral'] = 1.0  # Base smoothing

        lex_matches = {}
        for emotion, seed_words in EMOTION_LEXICON.items():
            matches = len(active_tokens.intersection(seed_words))
            lex_matches[emotion] = matches
            counts[emotion] += matches * 2.0

        # Mild prior conditioning based on sentiment (kept subordinate to lexicon hits)
        if sentiment == 'negative':
            counts['anger'] += 1.2
            counts['sadness'] += 1.0
            counts['fear'] += 0.5
        elif sentiment == 'positive':
            counts['joy'] += 3.0
        elif sentiment == 'neutral':
            counts['neutral'] += 2.0

        total = sum(counts.values()) or 1.0
        scores = {e: round(counts[e] / total, 3) for e in EMOTION_LABELS}

        # Determine top emotion
        top_emotion = max(scores.items(), key=lambda x: x[1])[0]

        # Determine Stance
        if scores['anger'] >= 0.35 or sentiment == 'negative':
            stance = 'oppose'
        elif scores['joy'] >= 0.35 or sentiment == 'positive':
            stance = 'support'
        else:
            stance = 'neutral'

        # Flag contagion risk only when genuine high-arousal anger/fear evidence backs the score
        anger_fear_hits = lex_matches.get('anger', 0) + lex_matches.get('fear', 0)
        high_arousal_hits = len(active_tokens.intersection(HIGH_CONTAGION_TERMS))
        has_contagion_evidence = (anger_fear_hits >= 2) or (high_arousal_hits >= 1 and anger_fear_hits >= 1)
        is_contagion = has_contagion_evidence and (scores['anger'] + scores['fear']) >= 0.45

        # Detect sarcasm: high-confidence positive sentiment + negative markers + common sarcasm patterns
        sarcasm_indicators = {
            'high_positive_confidence': scores.get('joy', 0) >= 0.6 or scores.get('positive', 0) >= 0.6 if 'positive' in scores else False,
            'sarcasm_marker_hits': sum(1 for m in _SARCASM_MARKERS if m in active_tokens),
            'sarcasm_pattern_matches': any(
                re.search(p, ' '.join(raw_tokens), re.IGNORECASE) for p in _SARCASM_PATTERNS
            ),
            'negation_of_positive': any(
                raw_tokens[idx - 1] in _NEGATORS
                for idx, tok in enumerate(raw_tokens)
                if any(m in tok for m in ['good', 'great', 'nice', 'best', 'love'])
            )
        }

        is_sarcastic = (
            sarcasm_indicators['high_positive_confidence'] and
            sarcasm_indicators['sarcasm_marker_hits'] >= 1 and
            (sarcasm_indicators['sarcasm_pattern_matches'] or sarcasm_indicators['negation_of_positive'])
        ) or (scores['anger'] + scores['fear'] >= 0.5 and len(active_tokens) <= 5)

        return {
            'top_emotion': top_emotion,
            'emotion_scores': scores,
            'stance': stance,
            'is_contagion_risk': is_contagion,
            'is_sarcastic': is_sarcastic
        }
