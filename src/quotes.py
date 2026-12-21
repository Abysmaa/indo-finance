"""Latest available quotes, separate from adjusted daily history."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import math
from threading import Lock
import time
import requests
from .database import DEFAULT_DB_PATH, get_connection

CODES = {'BBCA.JK': 'BBCA', 'BBRI.JK': 'BBRI', 'BMRI.JK': 'BMRI', '^JKSE': 'IHSG'}


def parse_quote(payload, ticker, checked):
    if payload.get('security', {}).get('code') != CODES[ticker]:
        raise ValueError('Simbol kuotasi tidak cocok')
    price = float(payload['summary']['price'])
    stamp = float(payload['summary']['lastTime'])
    # lastDate from this wrapper wrongly interprets seconds as milliseconds.
    observed = datetime.fromtimestamp(stamp, timezone.utc)
    if not math.isfinite(price) or price <= 0 or stamp > checked.timestamp() + 300 or observed.year < 2000:
        raise ValueError('Harga/waktu kuotasi tidak valid')
    return {'ticker': ticker, 'price': price, 'as_of': observed.isoformat(),
            'fetched_at': checked.isoformat(), 'precision': 'timestamp',
            'source': 'IDX REST Wrapper (Yahoo)', 'source_url': 'https://idx.anci.web.id/',
            'unit': 'index points' if ticker == '^JKSE' else 'IDR/share',
            'status': 'delay_unverified', 'basis': 'last_trade', 'error': None}


class QuoteService:
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path, self.lock = db_path, Lock()
        self.cached, self.expires = None, 0.0

    def snapshot(self):
        with self.lock:
            if self.cached is not None and time.monotonic() < self.expires:
                return self.cached
            checked = datetime.now(timezone.utc)
            def fetch(ticker):
                try:
                    response = requests.get(f'https://idx.anci.web.id/api/saham/{CODES[ticker]}/quote', timeout=(3, 5))
                    response.raise_for_status()
                    return parse_quote(response.json(), ticker, checked)
                except Exception as exc:
                    return {'ticker': ticker, 'price': None, 'as_of': None,
                            'fetched_at': checked.isoformat(), 'status': 'unavailable',
                            'source': 'IDX REST Wrapper', 'unit': '', 'precision': 'timestamp',
                            'error': f'Kuotasi gagal: {type(exc).__name__}'}
            with ThreadPoolExecutor(max_workers=4) as executor:
                rows = list(executor.map(fetch, CODES))
            with get_connection(self.db_path) as conn:
                for ticker in ('GC=F', 'USDIDR=X'):
                    row = conn.execute('SELECT * FROM price_observations WHERE ticker=? ORDER BY date DESC LIMIT 1', (ticker,)).fetchone()
                    rows.append({'ticker': ticker, 'price': row['close'] if row else None,
                                 'as_of': (row['observed_date'] or row['date']) if row else None,
                                 'fetched_at': row['fetched_at'] if row else None, 'precision': 'date',
                                 'source': row['source'] if row else 'Cache kosong',
                                 'unit': row['unit'] if row else '', 'status': 'end_of_day' if row else 'unavailable',
                                 'basis': 'daily_close', 'error': None if row else 'No observed daily cache',
                                 'fx_date': row['fx_date'] if row else None,
                                 'fx_status': row['fx_status'] if row else None,
                                 'session_verified': bool(row['session_verified']) if row else False})
            self.cached = {'quotes': rows, 'checked_at': checked.isoformat(),
                           'refresh_seconds': 60, 'realtime_verified': False}
            self.expires = time.monotonic() + 60
            return self.cached
