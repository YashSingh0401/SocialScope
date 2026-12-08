"""Main analysis pipeline integrating all ML components."""
import time
from ml.language.detector import detect
from ml.sentiment.predictor import SentimentModel
from ml.ner.extractor import EntityExtractor
from ml.emotion.predictor import EmotionPredictor
from ml.misinformation.toxicity import ToxicityModel, create_toxicity_model
from ml.sentiment.registry import PIPELINE_VERSION, MODEL_ID, REVISION


class Analyzer:
    def __init__(self, enable_toxicity: bool = True):
        self.sentiment = SentimentModel()
        self.ner = EntityExtractor()
        self.emotion = EmotionPredictor()
        self.toxicity = create_toxicity_model() if enable_toxicity else None

    def analyze(self, text: str) -> dict:
        """Enriches raw text with language detection, sentiment, entities, emotion, and toxicity."""
        start = time.perf_counter()
        lang_res = detect(text)
        lang = lang_res.get('language')
        sent_res = self.sentiment.predict(text, lang)
        entities = self.ner.extract_entities(text)
        emotion_res = self.emotion.predict(text, sent_res.get('sentiment'))
        toxicity_res = self.toxicity.predict(text) if self.toxicity else None

        result = {
            **lang_res,
            'sentiment': sent_res.get('sentiment'),
            'sentiment_score': sent_res.get('sentiment_score'),
            'calibrated_score': sent_res.get('calibrated_score'),
            'probabilities': sent_res.get('probabilities', {}),
            'sentiment_status': sent_res.get('sentiment_status'),
            'entities': entities,
            'emotion': emotion_res['top_emotion'],
            'emotion_scores': emotion_res['emotion_scores'],
            'stance': emotion_res['stance'],
            'is_contagion_risk': emotion_res['is_contagion_risk'],
            'is_sarcastic': emotion_res.get('is_sarcastic', False),
            'pipeline_version': PIPELINE_VERSION,
            'model_id': MODEL_ID,
            'model_revision': REVISION,
            'inference_ms': round((time.perf_counter() - start) * 1000, 2)
        }

        if toxicity_res:
            result.update({
                'toxicity_score': toxicity_res.get('toxicity_score', 0.0),
                'is_toxic': toxicity_res.get('is_toxic', False),
                'toxicity_labels': toxicity_res.get('label_scores', {}),
                'max_toxicity_label': toxicity_res.get('max_label', 'none'),
            })

        return result