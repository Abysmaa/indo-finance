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


def analyze_sentiment(text):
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
