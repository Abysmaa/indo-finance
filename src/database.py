"""SQLite persistence. Paths are independent of the terminal working directory."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "indoinvest.db"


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


def save_prices(rows, db_path=DEFAULT_DB_PATH):
    init_db(db_path)
    with get_connection(db_path) as conn:
        before = conn.total_changes
        conn.executemany("""INSERT INTO price_history(ticker,date,close,currency)
            VALUES (:ticker,:date,:close,:currency)
            ON CONFLICT(ticker,date) DO UPDATE SET
            close=excluded.close, currency=excluded.currency""", rows)
        return conn.total_changes - before


def save_news(rows, db_path=DEFAULT_DB_PATH):
    init_db(db_path)
    with get_connection(db_path) as conn:
        before = conn.total_changes
        conn.executemany("""INSERT INTO news_sentiment
            (ticker,title,url,description,published_at,fetched_at,source,score,label)
            VALUES (:ticker,:title,:url,:description,:published_at,:fetched_at,
                    :source,:score,:label)
            ON CONFLICT DO NOTHING""", rows)
        return conn.total_changes - before
