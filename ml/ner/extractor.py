"""Hybrid deterministic + multilingual ONNX Named Entity Recognition (NER) extractor."""
import re
from ml.ner.entity_types import (
    ORGANIZATION_KEYWORDS,
    LOCATION_KEYWORDS,
    INFRASTRUCTURE_KEYWORDS,
    SECURITY_THREAT_KEYWORDS
)
from ml.ner.onnx_ner import ONNXNERModel

_ORG_SUFFIXES = {
    'developers', 'ministry', 'department', 'agency', 'authority', 'commission',
    'council', 'committee', 'university', 'institute', 'labs', 'lab', 'corporation',
    'corp', 'inc', 'ltd', 'foundation', 'network', 'bank', 'board', 'force',
    'police', 'army', 'bureau', 'group', 'team'
}

_LOC_SUFFIXES = {
    'city', 'state', 'district', 'province', 'region', 'valley', 'coast',
    'border', 'island', 'harbor', 'bay', 'town', 'village', 'zone'
}

_LEADING_PROPER_STOPWORDS = {
    'the', 'this', 'that', 'these', 'those', 'just', 'watch', 'learn', 'see',
    'build', 'subscribe', 'drop', 'have', 'read', 'download', 'view', 'try',
    'products', 'resources', 'speakers', 'speaker', 'what', 'how', 'when',
    'where', 'why', 'breaking', 'urgent', 'update', 'important', 'note',
    'tune', 'from', 'explore', 'share', 'official', 'press', 'special'
}


class EntityExtractor:
    """Extracts critical intelligence entities (Organizations, Locations, Infrastructure, Threats)."""

    def __init__(self, use_onnx: bool = True):
        # Split multi-word vs single-word gazetteer entries so multi-word org/loc phrases
        # (e.g., "Ministry of Power") take priority over generic single-word matches ("Ministry")
        self._org_multi, self._org_single = self._split_and_build(ORGANIZATION_KEYWORDS)
        self._loc_multi, self._loc_single = self._split_and_build(LOCATION_KEYWORDS)
        self._infra_multi, self._infra_single = self._split_and_build(INFRASTRUCTURE_KEYWORDS)
        self._threat_multi, self._threat_single = self._split_and_build(SECURITY_THREAT_KEYWORDS)
        self._onnx_ner = ONNXNERModel(use_onnx=use_onnx) if use_onnx else None

        self._handle_re = re.compile(r'@(\w+)', re.UNICODE)
        self._hashtag_re = re.compile(r'#(\w+)', re.UNICODE)
        self._url_re = re.compile(r'https?://\S+|www\.\S+', re.IGNORECASE)
        self._sector_re = re.compile(r'\bSector\s+\d+[A-Za-z]?\b')
        self._speaker_line_re = re.compile(
            r'(?:Speakers?|Author|Host|Presenter)\s*:\s*([^\n\r]+)',
            re.IGNORECASE
        )
        self._title_person_re = re.compile(
            r'\b(?:Mr\.?|Mrs\.?|Ms\.?|Dr\.?|Prof\.?|PM|President|Minister|General|Gen\.?|'
            r'technologist|engineer|researcher|analyst|scientist|journalist|reporter|'
            r'spokesperson|director|founder|ceo|pianist|developer|officer|official|leader|activist)\s+'
            r'([A-Z][a-z]{1,25}(?:\s+[A-Z][a-z]{1,25}){1,2})'
        )
        self._cap_phrase_re = re.compile(
            r'\b([A-Z][A-Za-z0-9]{1,25}(?:\s+(?:of|for|and|&)\s+[A-Z][A-Za-z0-9]{1,25}|\s+[A-Z][A-Za-z0-9]{1,25}){1,4})\b'
        )
        self._person_name_re = re.compile(r'\b[A-Z][a-z]{1,25}(?:\s+[A-Z][a-z]{1,25}){1,3}\b')

    def _split_and_build(self, keywords):
        multi = [k for k in keywords if ' ' in k]
        single = [k for k in keywords if ' ' not in k]
        return (
            self._build_patterns(multi) if multi else None,
            self._build_patterns(single) if single else None,
        )

    def _build_patterns(self, keywords):
        sorted_kw = sorted(keywords, key=len, reverse=True)
        escaped = [re.escape(k) for k in sorted_kw]
        # Exclude Devanagari danda punctuation (\u0964, \u0965, \u0970) from word edges
        edge = r'[a-zA-Z0-9\u0900-\u0963\u0966-\u096F\u0971-\u097F]'
        return re.compile(rf'(?<!{edge})(' + '|'.join(escaped) + rf')(?!{edge})', re.IGNORECASE)

    def extract_entities(self, text: str) -> list[dict]:
        """Extracts tagged entities with offsets from text."""
        if not text or not isinstance(text, str):
            return []

        entities = []
        occupied_spans = set()

        # Pre-reserve URL spans so domains/paths are never mislabeled as entities
        for m in self._url_re.finditer(text):
            occupied_spans.update(range(m.start(), m.end()))

        def add_span(start: int, end: int, entity_text: str, label: str):
            if start >= end or any(s in occupied_spans for s in range(start, end)):
                return
            occupied_spans.update(range(start, end))
            entities.append({
                'text': entity_text,
                'label': label,
                'start': start,
                'end': end
            })

        def add_entity(match, label):
            add_span(match.start(), match.end(), match.group(0), label)

        def run_pattern(pattern, label):
            if pattern is None:
                return
            for m in pattern.finditer(text):
                add_entity(m, label)

        # 1. Mention handles (@actor) and Hashtags (#tag)
        for m in self._handle_re.finditer(text):
            add_entity(m, 'PERSON')
        for m in self._hashtag_re.finditer(text):
            add_entity(m, 'HASHTAG')

        # 2. Multi-word gazetteer matches and numbered sectors
        run_pattern(self._threat_multi, 'SECURITY_THREAT')
        run_pattern(self._infra_multi, 'INFRASTRUCTURE')
        run_pattern(self._org_multi, 'ORGANIZATION')
        run_pattern(self._loc_multi, 'LOCATION')
        for m in self._sector_re.finditer(text):
            add_entity(m, 'LOCATION')

        # 3. Contextual multi-word Title-Case phrases for Organizations and Locations
        for m in self._cap_phrase_re.finditer(text):
            phrase = m.group(1)
            start = m.start(1)
            end = m.end(1)
            # Trim leading non-entity Title-Case words (e.g., "The Reserve Bank" -> "Reserve Bank")
            while phrase:
                first_word = phrase.split(None, 1)[0]
                if first_word.lower() in _LEADING_PROPER_STOPWORDS or first_word.lower() in ('of', 'for', 'and', '&'):
                    rest = phrase[len(first_word):].lstrip()
                    start += len(phrase) - len(rest)
                    phrase = rest
                else:
                    break
            words = phrase.split()
            if len(words) < 2:
                continue
            last_lower = words[-1].lower()
            if last_lower in _ORG_SUFFIXES or any(w in ('of', 'for', '&') for w in words):
                add_span(start, end, phrase, 'ORGANIZATION')
            elif last_lower in _LOC_SUFFIXES:
                add_span(start, end, phrase, 'LOCATION')

        # 4. Single-word gazetteers
        run_pattern(self._threat_single, 'SECURITY_THREAT')
        run_pattern(self._infra_single, 'INFRASTRUCTURE')
        run_pattern(self._org_single, 'ORGANIZATION')
        run_pattern(self._loc_single, 'LOCATION')

        # 5. Contextual Person names (Speaker lines and honorific/role titles)
        for line_match in self._speaker_line_re.finditer(text):
            segment = line_match.group(1)
            seg_offset = line_match.start(1)
            for name_m in self._person_name_re.finditer(segment):
                add_span(seg_offset + name_m.start(), seg_offset + name_m.end(), name_m.group(0), 'PERSON')

        for m in self._title_person_re.finditer(text):
            add_span(m.start(1), m.end(1), m.group(1), 'PERSON')

        # 6. Neural multilingual ONNX NER fills uncovered PER/ORG/LOC spans
        if self._onnx_ner and self._onnx_ner.is_available:
            for ent in self._onnx_ner.extract(text):
                add_span(ent['start'], ent['end'], ent['text'], ent['label'])

        # Sort entities by appearance in text
        entities.sort(key=lambda x: x['start'])
        return entities
