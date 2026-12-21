"""SQLite persistence. Paths are independent of the terminal working directory."""
from contextlib import contextmanager
from pathlib import Path
import os
import sqlite3

DEFAULT_DB_PATH = Path(os.environ.get('INDOINVEST_DB_PATH', Path(__file__).resolve().parents[1] / 'data' / 'indoinvest.db'))


@contextmanager
def get_connection(db_path=DEFAULT_DB_PATH):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=30)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init_db(db_path=DEFAULT_DB_PATH):
    with get_connection(db_path) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS price_history (
                ticker TEXT NOT NULL,
                date TEXT NOT NULL,
                close REAL NOT NULL CHECK(close > 0),
                currency TEXT NOT NULL,
                PRIMARY KEY (ticker, date)
            );
            CREATE TABLE IF NOT EXISTS news_sentiment (
                id INTEGER PRIMARY KEY,
                ticker TEXT NOT NULL,
                title TEXT NOT NULL UNIQUE,
                url TEXT NOT NULL UNIQUE,
                description TEXT NOT NULL,
                published_at TEXT,
                fetched_at TEXT NOT NULL,
                source TEXT NOT NULL,
                score REAL NOT NULL CHECK(score BETWEEN -1 AND 1),
                label TEXT NOT NULL CHECK(label IN ('Positif','Netral','Negatif'))
            );
            CREATE INDEX IF NOT EXISTS news_ticker_date
                ON news_sentiment(ticker, published_at);
        """)
        # Serialize migration checks so a dashboard read and ingestion cannot
        # both attempt the same ALTER TABLE on an existing installation.
        conn.execute('BEGIN IMMEDIATE')
        columns = {row['name'] for row in conn.execute('PRAGMA table_info(price_history)')}
        additions = {
            'source': "TEXT NOT NULL DEFAULT 'Yahoo Finance (cache lama)'",
            'source_url': "TEXT NOT NULL DEFAULT 'https://finance.yahoo.com/'",
            'source_symbol': "TEXT NOT NULL DEFAULT ''",
            'price_basis': "TEXT NOT NULL DEFAULT 'adjusted_close'",
            'unit': "TEXT NOT NULL DEFAULT ''",
            'observed_date': 'TEXT',
            'fetched_at': 'TEXT',
        }
        for column, declaration in additions.items():
            if column not in columns:
                conn.execute(f'ALTER TABLE price_history ADD COLUMN {column} {declaration}')
        conn.execute('CREATE TABLE IF NOT EXISTS price_history_legacy AS SELECT * FROM price_history')
        conn.execute('''CREATE TABLE IF NOT EXISTS price_observations (
            ticker TEXT NOT NULL, date TEXT NOT NULL, close REAL NOT NULL CHECK(close>0),
            currency TEXT NOT NULL, source TEXT NOT NULL, source_url TEXT NOT NULL,
            source_symbol TEXT NOT NULL, price_basis TEXT NOT NULL, unit TEXT NOT NULL,
            observed_date TEXT NOT NULL, fetched_at TEXT NOT NULL,
            is_observed INTEGER NOT NULL CHECK(is_observed=1),
            session_verified INTEGER NOT NULL DEFAULT 0,
            session_close_at TEXT, calendar_note TEXT,
            raw_close REAL, fx_date TEXT, fx_rate REAL, fx_source TEXT, fx_status TEXT,
            PRIMARY KEY(ticker,date))''')
        news_columns = {row['name'] for row in conn.execute('PRAGMA table_info(news_sentiment)')}
        for column, declaration in {'available_at': 'TEXT', 'model_version': "TEXT NOT NULL DEFAULT 'lexicon-v1-legacy'"}.items():
            if column not in news_columns:
                conn.execute(f'ALTER TABLE news_sentiment ADD COLUMN {column} {declaration}')


def save_observations(rows, db_path=DEFAULT_DB_PATH):
    import math
    from datetime import date
    import pandas as pd
    rows = list(rows)
    fields = ('ticker','date','close','currency','source','source_url','source_symbol','price_basis','unit',
              'observed_date','fetched_at','is_observed','session_verified','session_close_at','calendar_note',
              'raw_close','fx_date','fx_rate','fx_source','fx_status')
    for row in rows:
        if not math.isfinite(row['close']) or row['close'] <= 0 or row['date'] != row['observed_date']:
            raise ValueError('Observation must be positive, finite and have its own session date')
        date.fromisoformat(row['date'])
        fetched=pd.to_datetime(row.get('fetched_at'),utc=True,errors='coerce')
        if pd.isna(fetched) or row['date']>str(fetched.date()):
            raise ValueError('Invalid fetch timestamp or future observation')
        if not all(row.get(key) for key in ('ticker','source','source_symbol','price_basis','unit','fetched_at')):
            raise ValueError('Observation provenance is incomplete')
        if row.get('fx_date') and row['fx_date'] > row['date']:
            raise ValueError('Future FX date is ineligible')
        if row.get('fx_rate') is not None:
            if not math.isfinite(row['fx_rate']) or row['fx_rate']<=0 or not row.get('fx_source'):
                raise ValueError('Invalid FX conversion provenance')
    init_db(db_path)
    values = [{key: row.get(key) for key in fields} for row in rows]
    with get_connection(db_path) as conn:
        before = conn.total_changes
        updates = ','.join(f'{key}=excluded.{key}' for key in fields if key not in ('ticker','date'))
        conn.executemany(f"INSERT INTO price_observations ({','.join(fields)}) VALUES ({','.join(':'+key for key in fields)}) ON CONFLICT(ticker,date) DO UPDATE SET {updates}", values)
        return conn.total_changes - before


def save_prices(rows, db_path=DEFAULT_DB_PATH):
    init_db(db_path)
    rows = [{'source': 'Yahoo Finance (cache lama)', 'source_url': 'https://finance.yahoo.com/',
             'source_symbol': row['ticker'], 'price_basis': 'adjusted_close', 'unit': '',
             'observed_date': None, 'fetched_at': None, **row} for row in rows]
    with get_connection(db_path) as conn:
        before = conn.total_changes
        conn.executemany("""INSERT INTO price_history
            (ticker,date,close,currency,source,source_url,source_symbol,price_basis,unit,observed_date,fetched_at)
            VALUES (:ticker,:date,:close,:currency,:source,:source_url,:source_symbol,:price_basis,:unit,:observed_date,:fetched_at)
            ON CONFLICT(ticker,date) DO UPDATE SET
            close=excluded.close, currency=excluded.currency, source=excluded.source,
            source_url=excluded.source_url, source_symbol=excluded.source_symbol,
            price_basis=excluded.price_basis, unit=excluded.unit,
            observed_date=excluded.observed_date, fetched_at=excluded.fetched_at""", rows)
        return conn.total_changes - before


def save_news(rows, db_path=DEFAULT_DB_PATH):
    init_db(db_path)
    rows = [{'available_at': row.get('fetched_at'), 'model_version': 'lexicon-v1-legacy', **row} for row in rows]
    with get_connection(db_path) as conn:
        before = conn.total_changes
        conn.executemany("""INSERT INTO news_sentiment
            (ticker,title,url,description,published_at,fetched_at,source,score,label,available_at,model_version)
            VALUES (:ticker,:title,:url,:description,:published_at,:fetched_at,
                    :source,:score,:label,:available_at,:model_version)
            ON CONFLICT DO NOTHING""", rows)
        return conn.total_changes - before
