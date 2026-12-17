"""Fetch daily adjusted closes and Indonesian Google News RSS into SQLite."""
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import logging
from urllib.parse import urlencode

import feedparser
import numpy as np
import pandas as pd
import requests
import yfinance as yf

from .database import DEFAULT_DB_PATH, save_news, save_prices
from .sentiment import analyze_sentiment, clean_text

logger = logging.getLogger(__name__)
TICKERS = ('BBCA.JK', 'BBRI.JK', 'BMRI.JK', '^JKSE', 'GC=F', 'USDIDR=X')
PRICE_UNITS = {ticker: 'IDR/share' for ticker in TICKERS}
PRICE_UNITS.update({'GC=F': 'IDR/troy ounce', '^JKSE': 'index points', 'USDIDR=X': 'IDR/USD'})
NEWS_QUERIES = {
    'BBCA.JK': '"saham BBCA" OR "Bank Central Asia"',
    'BBRI.JK': '"saham BBRI" OR "Bank Rakyat Indonesia"',
    'BMRI.JK': '"saham BMRI" OR "Bank Mandiri"',
    '^JKSE': 'IHSG',
    'GC=F': '"harga emas antam"',
}


def fetch_prices(start=None, end=None, db_path=DEFAULT_DB_PATH):
    """Return stored-row counts and per-source errors; end date is exclusive.

    Defaults to three calendar years. FX is also cached. GC=F closes are
    IDR/troy ounce: (USD/troy ounce) * (IDR/USD), NOT divided by 31.1035.
    ^JKSE remains index points. No backward-fill or zero-fill is used.
    The result's units field describes prices stored under each ticker.
    """
    end = pd.Timestamp(end or date.today()).normalize()
    start = pd.Timestamp(start).normalize() if start else end - pd.DateOffset(years=3)
    if start >= end:
        raise ValueError('start harus sebelum end')
    series, errors = {}, {}
    for ticker in TICKERS:
        try:
            frame = yf.download(ticker, start=start, end=end, interval='1d',
                                auto_adjust=True, progress=False, threads=False,
                                multi_level_index=False, timeout=20)
            if frame is None or frame.empty:
                raise ValueError('Respons harga kosong')
            close = pd.to_numeric(frame['Close'], errors='coerce')
            close.index = pd.to_datetime(close.index).tz_localize(None).normalize()
            close = close[~close.index.duplicated(keep='last')]
            close = close.where(np.isfinite(close) & (close > 0)).dropna()
            if close.empty:
                raise ValueError('Tidak ada harga penutupan valid')
            series[ticker] = close
        except Exception as exc:
            errors[ticker] = str(exc)
            logger.warning('Harga %s gagal: %s', ticker, exc)

    counts = {}
    if series:
        aligned = pd.concat(series, axis=1, sort=True).sort_index().ffill()
        if 'GC=F' in aligned:
            if 'USDIDR=X' in aligned:
                # Fill the USD gold and FX legs separately BEFORE conversion:
                # an FX move on a gold holiday is still a real IDR price move.
                with np.errstate(over='ignore', invalid='ignore'):
                    aligned['GC=F'] *= aligned['USDIDR=X']
            else:
                aligned = aligned.drop(columns='GC=F')
                errors['GC=F'] = 'Konversi emas gagal: kurs USDIDR=X tidak tersedia'
        for ticker in aligned:
            valid = aligned[ticker].where(np.isfinite(aligned[ticker]) & (aligned[ticker] > 0)).dropna()
            if len(valid) < aligned[ticker].notna().sum():
                errors[ticker] = 'Harga hasil konversi tidak finite/positif; baris invalid tidak disimpan'
            currency = 'POINTS' if ticker == '^JKSE' else 'IDR'
            rows = [{'ticker': ticker, 'date': day.date().isoformat(),
                     'close': float(value), 'currency': currency}
                    for day, value in valid.items()]
            try:
                counts[ticker] = save_prices(rows, db_path)
            except Exception as exc:
                errors[ticker] = str(exc)
                logger.warning('Penyimpanan harga %s gagal: %s', ticker, exc)
    return {'saved': counts, 'errors': errors, 'units': PRICE_UNITS.copy()}


def _published_at(entry):
    value = entry.get('published') or entry.get('updated')
    if not value:
        return None
    try:
        timestamp = parsedate_to_datetime(value)
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return timestamp.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError):
        return None


def fetch_news(queries=None, db_path=DEFAULT_DB_PATH, limit=30):
    """Fetch/scored RSS entries; duplicate URLs OR titles are ignored globally."""
    if limit < 1:
        raise ValueError('limit minimal 1')
    counts, fetched, errors = {}, {}, {}
    for ticker, query in (NEWS_QUERIES if queries is None else queries).items():
        try:
            url = 'https://news.google.com/rss/search?' + urlencode(
                {'q': query, 'hl': 'id', 'gl': 'ID', 'ceid': 'ID:id'})
            response = requests.get(url, timeout=20,
                                    headers={'User-Agent': 'IndoInvestSentinel/0.1'})
            response.raise_for_status()
            feed = feedparser.parse(response.content)
            if not feed.entries:
                raise ValueError('RSS kosong atau tidak dapat dibaca')
            if feed.get('bozo'):
                logger.warning('RSS %s memiliki peringatan parser: %s',
                               ticker, feed.get('bozo_exception'))
            rows = []
            for entry in feed.entries[:limit]:
                title = clean_text(entry.get('title', ''))
                link = entry.get('link', '').strip()
                if not title or not link.startswith(('https://', 'http://')):
                    continue
                description = clean_text(entry.get('summary', ''))
                rows.append({'ticker': ticker, 'title': title, 'url': link,
                             'description': description,
                             'published_at': _published_at(entry),
                             'fetched_at': datetime.now(timezone.utc).isoformat(),
                             'source': clean_text(entry.get('source', {}).get('title', 'Google News')),
                             **analyze_sentiment(title + ' ' + description)})
            if not rows:
                raise ValueError('Tidak ada entri berita valid')
            fetched[ticker] = len(rows)
            counts[ticker] = save_news(rows, db_path)
        except Exception as exc:
            errors[ticker] = str(exc)
            logger.warning('Berita %s gagal: %s', ticker, exc)
    return {'saved': counts, 'fetched': fetched, 'errors': errors}
