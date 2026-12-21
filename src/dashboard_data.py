"""Dashboard data loading, background ingestion, and synthetic demo data."""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .database import DEFAULT_DB_PATH, get_connection, init_db
from .data_fetcher import fetch_news, fetch_prices

ASSETS = {'BBCA.JK': 'Bank Central Asia', 'BBRI.JK': 'Bank Rakyat Indonesia',
          'BMRI.JK': 'Bank Mandiri', '^JKSE': 'IHSG', 'GC=F': 'Emas (IDR/oz)'}


def load_data(db_path=DEFAULT_DB_PATH):
    init_db(db_path)
    with get_connection(db_path) as conn:
        prices = pd.read_sql_query('SELECT * FROM price_history ORDER BY date', conn)
        news = pd.read_sql_query('SELECT * FROM news_sentiment ORDER BY published_at DESC', conn)
    prices['date'] = pd.to_datetime(prices['date'])
    news['published_at'] = pd.to_datetime(news['published_at'], utc=True, errors='coerce')
    news['day'] = news['published_at'].dt.tz_convert('Asia/Jakarta').dt.tz_localize(None).dt.normalize()
    return prices[prices['ticker'].isin(ASSETS)], news


class Ingestion:
    """One price and one RSS job at a time across sessions; retry is explicit."""
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        self.executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix='ingestion')
        self.lock = Lock()
        self.jobs = {}

    def _run(self, function):
        started = datetime.now(timezone.utc).isoformat()
        try:
            result = function(db_path=self.db_path)
        except Exception as exc:
            result = {'errors': {'proses': str(exc)}}
        return {**result, 'started_at': started, 'finished_at': datetime.now(timezone.utc).isoformat()}

    def start(self, prices=True, news=True):
        with self.lock:
            for kind, needed, function in (('Harga', prices, fetch_prices), ('Berita', news, fetch_news)):
                previous = self.jobs.get(kind)
                if needed and (previous is None or previous.done()):
                    self.jobs[kind] = self.executor.submit(self._run, function)

    def status(self):
        with self.lock:
            result = {}
            for kind, future in self.jobs.items():
                if not future.done():
                    result[kind] = {'running': True}
                else:
                    try:
                        result[kind] = {'running': False, **future.result()}
                    except Exception as exc:
                        result[kind] = {'running': False, 'errors': {'proses': str(exc)}}
            return result


def demo_data():
    """Deterministic synthetic data; never persisted or mixed with live data."""
    dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=756)
    rng = np.random.default_rng(42)
    rows, articles = [], []
    for i, ticker in enumerate(ASSETS):
        values = [9000, 4500, 6500, 7000, 32_000_000][i] * np.exp(
            np.cumsum(rng.normal(.00025 + i * .00003, .011 + i * .001, len(dates))))
        rows.extend({'ticker': ticker, 'date': day, 'close': value,
                     'currency': 'POINTS' if ticker == '^JKSE' else 'IDR'}
                    for day, value in zip(dates, values))
        for j, day in enumerate(dates[::3]):
            score = float(rng.choice([-1, 0, 1]))
            label = 'Positif' if score > 0 else 'Negatif' if score < 0 else 'Netral'
            articles.append({'ticker': ticker, 'title': f'[DEMO] {ASSETS[ticker]} — skenario {label.lower()} {j + 1}',
                             'description': 'Berita sintetis untuk demonstrasi dashboard.',
                             'url': None, 'source': 'Simulasi', 'score': score, 'label': label,
                             'published_at': day.tz_localize('Asia/Jakarta').tz_convert('UTC'), 'day': day})
    return pd.DataFrame(rows), pd.DataFrame(articles)
