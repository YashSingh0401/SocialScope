import unittest
from ml.ner.extractor import EntityExtractor


class NERTests(unittest.TestCase):
    def setUp(self):
        self.extractor = EntityExtractor()

    def test_extracts_handles_and_hashtags(self):
        text = "Emergency alert from @official_ops regarding #Blackout in Sector 4."
        entities = self.extractor.extract_entities(text)
        labels = {e['label'] for e in entities}
        self.assertIn('PERSON', labels)
        self.assertIn('HASHTAG', labels)
        self.assertIn('SECURITY_THREAT', labels)

    def test_extracts_bilingual_threat_terms(self):
        text_hi = "पावर ग्रिड पर बड़ा साइबर हमला हुआ है।"
        entities_hi = self.extractor.extract_entities(text_hi)
        labels_hi = [e['label'] for e in entities_hi]
        self.assertIn('INFRASTRUCTURE', labels_hi)
        self.assertIn('SECURITY_THREAT', labels_hi)

    def test_handles_empty_and_noise_text(self):
        self.assertEqual(self.extractor.extract_entities(""), [])
        self.assertEqual(self.extractor.extract_entities(None), [])
        self.assertEqual(self.extractor.extract_entities("Just a normal day."), [])

    def test_extracts_persons_orgs_locations_without_url_leak(self):
        text = (
            "ISRO mission director Dr. Vikram Patel briefed Ministry of Power from Sector 4. "
            "Read Neon Blog at https://isro.gov.in/Sector/4\n"
            "यह हमला।"
        )
        entities = self.extractor.extract_entities(text)
        by_label = {(e['text'], e['label']) for e in entities}
        self.assertIn(('ISRO', 'ORGANIZATION'), by_label)
        self.assertIn(('Vikram Patel', 'PERSON'), by_label)
        self.assertIn(('Ministry of Power', 'ORGANIZATION'), by_label)
        self.assertIn(('Sector 4', 'LOCATION'), by_label)
        self.assertIn(('हमला', 'SECURITY_THREAT'), by_label)
        self.assertNotIn(('Neon Blog', 'PERSON'), by_label)
        self.assertFalse(any('isro.gov.in' in e['text'] for e in entities))

    def test_onnx_multilingual_ner_discovers_unseen_en_and_hi_entities(self):
        if not (self.extractor._onnx_ner and self.extractor._onnx_ner.is_available):
            self.skipTest("Multilingual ONNX NER model not installed in .runtime/models/ner")

        en_ents = {(e['text'], e['label']) for e in self.extractor.extract_entities(
            "Sundar Pichai met Sam Altman in San Francisco to discuss Anthropic."
        )}
        self.assertIn(('Sundar Pichai', 'PERSON'), en_ents)
        self.assertIn(('Sam Altman', 'PERSON'), en_ents)
        self.assertIn(('San Francisco', 'LOCATION'), en_ents)
        self.assertIn(('Anthropic', 'ORGANIZATION'), en_ents)

        hi_ents = {(e['text'], e['label']) for e in self.extractor.extract_entities(
            "विराट कोहली और रोहित शर्मा कल बेंगलुरु में अभ्यास करेंगे।"
        )}
        self.assertIn(('विराट कोहली', 'PERSON'), hi_ents)
        self.assertIn(('बेंगलुरु', 'LOCATION'), hi_ents)


if __name__ == '__main__':
    unittest.main()
