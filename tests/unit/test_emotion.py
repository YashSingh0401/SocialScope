import unittest
from ml.emotion.predictor import EmotionPredictor


class EmotionTests(unittest.TestCase):
    def setUp(self):
        self.predictor = EmotionPredictor()

    def test_predicts_anger_and_oppose_stance(self):
        text = "I hate this corrupt scandal! Boycott this terrible liar!"
        res = self.predictor.predict(text, sentiment='negative')
        self.assertEqual(res['top_emotion'], 'anger')
        self.assertEqual(res['stance'], 'oppose')
        self.assertTrue(res['is_contagion_risk'])

    def test_predicts_joy_and_support_stance(self):
        text = "Huge victory! Congratulations to the entire team on this wonderful success!"
        res = self.predictor.predict(text, sentiment='positive')
        self.assertEqual(res['top_emotion'], 'joy')
        self.assertEqual(res['stance'], 'support')
        self.assertFalse(res['is_contagion_risk'])

    def test_hindi_emotion_prediction(self):
        text_hi = "मुझे बहुत खुशी और गर्व है इस बड़ी जीत पर।"
        res_hi = self.predictor.predict(text_hi, sentiment='positive')
        self.assertEqual(res_hi['top_emotion'], 'joy')
        self.assertEqual(res_hi['stance'], 'support')
        # Ensure Devanagari matra words actually matched lexicon rather than only sentiment prior
        res_hi_no_prior = self.predictor.predict(text_hi)
        self.assertEqual(res_hi_no_prior['top_emotion'], 'joy')

    def test_neutral_reportage(self):
        text = "The committee convened at nine o'clock in the regional hall."
        res = self.predictor.predict(text, sentiment='neutral')
        self.assertEqual(res['top_emotion'], 'neutral')
        self.assertEqual(res['stance'], 'neutral')

    def test_mundane_negative_complaint_not_flagged_contagion(self):
        text = "The delivery was late and the package was broken. Very disappointing."
        res = self.predictor.predict(text, sentiment='negative')
        self.assertEqual(res['stance'], 'oppose')
        self.assertEqual(res['top_emotion'], 'sadness')
        self.assertFalse(res['is_contagion_risk'])

    def test_negation_suppresses_joy_match(self):
        text = "I am not happy with this terrible outage."
        res = self.predictor.predict(text, sentiment='negative')
        self.assertNotEqual(res['top_emotion'], 'joy')
        self.assertFalse(res['is_contagion_risk'])


if __name__ == '__main__':
    unittest.main()
