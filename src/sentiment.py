"""Lightweight Indonesian financial lexicon; no model download required."""
import re
from html import unescape
from html.parser import HTMLParser

POSITIVE = frozenset('naik menguat meningkat tumbuh pertumbuhan untung keuntungan laba positif optimistis optimisme surplus dividen pulih pemulihan ekspansi melonjak rekor'.split())
NEGATIVE = frozenset('turun melemah merosot anjlok rugi kerugian negatif pesimistis defisit krisis gagal bangkrut tertekan resesi koreksi jatuh penurunan'.split())
NEGATIONS = {'tidak', 'tak', 'bukan', 'belum'}


class _TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def clean_text(text):
    parser = _TextParser()
    parser.feed(unescape(text or ''))
    return ' '.join(' '.join(parser.parts).split())


def analyze_legacy(text):
    tokens = re.findall(r'[a-z]+', clean_text(text).lower())
    values = []
    for index, token in enumerate(tokens):
        value = 1 if token in POSITIVE else -1 if token in NEGATIVE else 0
        if value:
            if any(t in NEGATIONS for t in tokens[max(0, index - 2):index]):
                value *= -1
            values.append(value)
    score = sum(values) / len(values) if values else 0.0
    return {'score': score, 'label': 'Positif' if score > 0 else 'Negatif' if score < 0 else 'Netral'}


MODEL_VERSION = 'id-finance-lexicon-v2.0.0'
PHRASES = {
    'tidak hanya': None, 'kenaikan laba': 1, 'penurunan laba': -1,
    'laba bersih tumbuh': 1, 'laba meningkat': 1, 'laba turun': -1,
    'rugi mengecil': 1, 'kerugian menyusut': 1, 'kerugian membengkak': -1,
    'kinerja membaik': 1, 'pendapatan turun': -1, 'pendapatan meningkat': 1,
    'kenaikan suku bunga': 0, 'suku bunga naik': 0,
}
CONTRAST = {'tetapi', 'namun', 'meski', 'walau'}
INTENSIFIERS = {'sangat', 'tajam', 'signifikan'}


def analyze_sentiment(text):
    tokens = re.findall(r'[a-z]+|[.!?;,]', clean_text(text).lower())
    values = []
    boundary = 0
    last_contrast = max((i for i,t in enumerate(tokens) if t in CONTRAST), default=-1)
    i = 0
    phrases = sorted(PHRASES, key=lambda p: len(p.split()), reverse=True)
    while i < len(tokens):
        token = tokens[i]
        if token in CONTRAST or token in '.!?;,':
            boundary = i+1; i += 1; continue
        phrase = next((p for p in phrases if tokens[i:i+len(p.split())] == p.split()), None)
        width = len(phrase.split()) if phrase else 1
        value = PHRASES[phrase] if phrase else 1 if token in POSITIVE else -1 if token in NEGATIVE else 0
        if value:
            previous = tokens[max(boundary, i-3):i]
            negations = sum(t in NEGATIONS and (j+1>=len(previous) or previous[j+1]!='hanya') for j,t in enumerate(previous))
            if negations % 2: value *= -1
            if any(t in INTENSIFIERS for t in previous[-2:]): value *= 1.5
            if last_contrast >= 0: value *= 1.5 if i > last_contrast else .5
            values.append(float(value))
        i += width
    score = sum(values)/sum(abs(v) for v in values) if values else 0.
    return {'score': score, 'label': 'Positif' if score>0 else 'Negatif' if score<0 else 'Netral',
            'model_version': MODEL_VERSION}
