import unittest
from ml.language.detector import detect


class LanguageTests(unittest.TestCase):
    def test_insufficient_language_evidence(self):
        for text in ['123456','🎉','http://example.com','@username']:
            with self.subTest(text=text):
                self.assertEqual(detect(text)['language'],'und')

    def test_clear_english_and_hindi(self):
        self.assertEqual(detect('The students are studying in the university library today.')['language'],'en')
        self.assertEqual(detect('यह सेवा बहुत खराब है। मैं बहुत निराश और नाराज़ हूँ।')['language'],'hi')

    def test_hindi_devanagari_fallback_and_marathi_preserved(self):
        # Short Hindi text that langid scores below 0.8 should resolve to 'hi' via Devanagari fallback
        res_hi = detect('आपकी मदद के लिए बहुत धन्यवाद। आपने बहुत अच्छा काम किया।')
        self.assertEqual(res_hi['language'], 'hi')
        self.assertEqual(res_hi['language_status'], 'detected')
        # Confident Marathi detection remains preserved
        res_mr = detect('तुमच्या मदतीबद्दल खूप धन्यवाद. तुम्ही खूप चांगले काम केले.')
        self.assertEqual(res_mr['language'], 'mr')
        self.assertEqual(detect(None)['language'], 'und')
