"""Entity types and taxonomy for SocialScope intelligence extraction."""

ENTITY_TYPES = {
    'ORGANIZATION': 'Official bodies, state institutions, defense forces, media, tech platforms',
    'LOCATION': 'Geographic locations, border zones, cities, provinces, districts',
    'PERSON': 'Identified leaders, officials, public figures, actor references',
    'INFRASTRUCTURE': 'Critical national infrastructure, telecommunications, power grid, transport',
    'SECURITY_THREAT': 'Cyber threats, attacks, sabotage, security alerts, weapon systems',
    'HASHTAG': 'Campaign and narrative coordination markers'
}

# Bilingual gazetteer / keyword dictionaries for English & Hindi/Devanagari
ORGANIZATION_KEYWORDS = {
    'ntro', 'cert-in', 'drdo', 'isro', 'indian army', 'iaf', 'navy', 'bsf', 'crpf',
    'police', 'ministry', 'parliament', 'government', 'rbi', 'intelligence bureau', 'raw',
    'cbi', 'nia', 'sebi', 'nasa', 'nato', 'united nations', 'who', 'bbc', 'reuters', 'pti', 'ani',
    'google for developers', 'google antigravity', 'google', 'openai', 'anthropic', 'microsoft',
    'meta', 'nvidia', 'apple', 'amazon', 'github',
    'twitter', 'telegram', 'reddit', 'youtube', 'whatsapp', 'facebook', 'instagram', 'linkedin',
    'सरकार', 'पुलिस', 'सेना', 'मंत्रालय', 'खुफिया', 'इसरो', 'डीआरडीओ', 'रक्षा मंत्रालय', 'गृह मंत्रालय'
}

LOCATION_KEYWORDS = {
    'delhi', 'new delhi', 'mumbai', 'bengaluru', 'bangalore', 'hyderabad', 'kolkata', 'chennai',
    'jammu', 'kashmir', 'srinagar', 'ladakh', 'punjab', 'assam', 'manipur', 'arunachal',
    'uttar pradesh', 'maharashtra', 'gujarat', 'karnataka', 'tamil nadu', 'kerala', 'bihar', 'rajasthan',
    'india', 'pakistan', 'china', 'tibet', 'bangladesh', 'myanmar',
    'washington', 'london', 'beijing', 'moscow', 'tokyo', 'singapore', 'dubai', 'usa', 'uk',
    'दिल्ली', 'नई दिल्ली', 'मुंबई', 'बेंगलुरु', 'हैदराबाद', 'कोलकाता', 'चेन्नई',
    'जम्मू', 'कश्मीर', 'लद्दाख', 'पंजाब', 'भारत', 'श्रीनगर', 'उत्तर प्रदेश', 'महाराष्ट्र', 'पाकिस्तान', 'चीन'
}

INFRASTRUCTURE_KEYWORDS = {
    'power grid', 'grid', 'substation', 'transmission', 'nuclear plant', 'satellite',
    'refinery', 'pipeline', 'telecom', 'tower', 'fiber optic', 'airport', 'railway', 'station',
    'server', 'datacenter', 'gateway', 'switch', 'scada', 'hospital', 'highway', 'expressway', 'metro',
    'पावर ग्रिड', 'ग्रिड', 'सबस्टेशन', 'बिजली', 'दूरसंचार', 'उपग्रह', 'हवाई अड्डा', 'हवाईअड्डा',
    'रेलवे', 'अस्पताल', 'मेट्रो', 'राजमार्ग'
}

SECURITY_THREAT_KEYWORDS = {
    'blackout', 'blackouts', 'breach', 'breaches', 'cyberattack', 'malware', 'ransomware', 'exploit',
    'phishing', 'ddos', 'sabotage', 'blast', 'explosion', 'leak', 'espionage', 'incursion', 'ambush',
    'threat', 'compromised', 'outage', 'outages', 'alert', 'emergency', 'attack', 'attacks',
    'hacked', 'hijack', 'disinformation', 'misinformation', 'propaganda', 'botnet',
    'हमला', 'हमले', 'हैक', 'विस्फोट', 'ब्लाकआउट', 'धमाका', 'जासूसी', 'खतरा', 'सेंधमारी',
    'साइबर हमला', 'साजिश', 'अफवाह', 'आतंकी'
}
