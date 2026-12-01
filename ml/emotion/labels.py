"""Emotion and Stance classification labels and multilingual lexicons."""

EMOTION_LABELS = ['anger', 'fear', 'joy', 'sadness', 'surprise', 'neutral']

STANCE_LABELS = ['support', 'oppose', 'neutral']

# High-precision bilingual seed lexicon for affective signals
EMOTION_LEXICON = {
    'anger': {
        'angry', 'furious', 'rage', 'boycott', 'scandal', 'corrupt', 'disgrace', 'outrage',
        'hate', 'shameful', 'liar', 'treason', 'betrayal', 'corrupted', 'fraud', 'scam',
        'गुस्सा', 'नाराज़', 'बहिष्कार', 'धोखा', 'शर्मनाक', 'भ्रष्ट', 'घोटाला', 'क्रोध', 'साजिश'
    },
    'fear': {
        'panic', 'terrified', 'danger', 'threat', 'collapse', 'alert', 'crisis', 'breach',
        'unsafe', 'dread', 'warning', 'emergency', 'blackout', 'attack', 'cyberattack', 'riot',
        'डर', 'खतरा', 'आतंक', 'आपातकाल', 'तबाही', 'असुरक्षित', 'संकट', 'दहशत', 'हमला', 'ब्लाकआउट'
    },
    'joy': {
        'happy', 'proud', 'wonderful', 'excellent', 'victory', 'congratulations', 'celebrate',
        'love', 'loved', 'success', 'bravo', 'splendid', 'friendly', 'thank', 'helpful',
        'खुशी', 'गर्व', 'बधाई', 'सफल', 'जीत', 'शानदार', 'उत्साह', 'सुंदर', 'धन्यवाद', 'अच्छी', 'अच्छा'
    },
    'sadness': {
        'sad', 'tragedy', 'mourning', 'grief', 'heartbroken', 'loss', 'condolences', 'shattered',
        'disappointing', 'disappointed', 'broken', 'useless', 'waste', 'terrible', 'awful',
        'दुख', 'दुखी', 'शोक', 'निराशा', 'निराश', 'मातम', 'आंसू', 'पीड़ा', 'बेकार', 'बर्बाद', 'खराब'
    },
    'surprise': {
        'shocking', 'unbelievable', 'unprecedented', 'unexpected', 'astonishing', 'stunned',
        'हैरान', 'स्तब्ध', 'अविश्वसनीय', 'अचानक'
    }
}

# High-arousal terms indicating viral panic, hostility, or mobilization risk
HIGH_CONTAGION_TERMS = {
    'boycott', 'scandal', 'corrupt', 'outrage', 'treason', 'betrayal', 'furious', 'rage',
    'panic', 'terrified', 'threat', 'collapse', 'alert', 'crisis', 'breach', 'emergency',
    'blackout', 'attack', 'cyberattack', 'riot',
    'बहिष्कार', 'घोटाला', 'भ्रष्ट', 'क्रोध', 'साजिश', 'आतंक', 'आपातकाल', 'तबाही',
    'दहशत', 'संकट', 'हमला', 'ब्लाकआउट', 'खतरा'
}
