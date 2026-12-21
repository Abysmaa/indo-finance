"""Run from the project root: python -m scripts.smoke_test."""
import argparse
from datetime import date, timedelta
import json
import logging
from pathlib import Path
import tempfile

from src.database import DEFAULT_DB_PATH, get_connection, init_db, save_news
from src.data_fetcher import TICKERS, fetch_news, fetch_prices


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, help='Use a persistent database (default: fresh temporary DB)')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    with tempfile.TemporaryDirectory(prefix='indoinvest-smoke-') as temp:
        db_path = args.db or Path(temp) / 'smoke.db'
        init_db(db_path)
        prices = fetch_prices(start=date.today() - timedelta(days=45), db_path=db_path)
        news = fetch_news(db_path=db_path, limit=5)
        print(json.dumps({'database': str(db_path), 'prices': prices, 'news': news}, indent=2))
        with get_connection(db_path) as conn:
            counts = dict(conn.execute('SELECT ticker, COUNT(*) FROM price_history GROUP BY ticker'))
            news_count = conn.execute('SELECT COUNT(*) FROM news_sentiment').fetchone()[0]
            sample = conn.execute('SELECT * FROM news_sentiment LIMIT 1').fetchone()
            native=[dict(row) for row in conn.execute('''SELECT ticker,COUNT(*) observations,
                    MIN(observed_date) first_observed,MAX(observed_date) last_observed,
                    SUM(CASE WHEN session_verified=0 THEN 1 ELSE 0 END) unverified_sessions,
                    MAX(fetched_at) last_fetched FROM price_observations GROUP BY ticker''')]
            integrity=conn.execute('PRAGMA integrity_check').fetchone()[0]
        print(json.dumps({'native_observations':native,'sqlite_integrity':integrity},indent=2))
        assert all(row['observations']>0 for row in native) and len(native)==len(TICKERS),native
        assert integrity=='ok',integrity
        assert not prices['errors'], f"Fetch harga gagal: {prices['errors']}"
        assert not news['errors'], f"Fetch berita gagal: {news['errors']}"
        assert all(counts.get(ticker, 0) > 0 for ticker in TICKERS), counts
        assert all(news['fetched'].values()) and news_count > 0, 'Berita kosong'
        assert sample is not None
        assert save_news([dict(sample)], db_path) == 0, 'Deduplikasi gagal'
        print(f'PASS: {sum(counts.values())} baris harga, {news_count} berita; deduplikasi OK.')
        if args.db is None:
            print(f'DB tes sementara akan dihapus. Gunakan --db "{DEFAULT_DB_PATH}" untuk menyimpan hasil.')


if __name__ == '__main__':
    main()
