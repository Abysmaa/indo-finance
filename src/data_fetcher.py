"""Fetch daily adjusted closes and Indonesian Google News RSS into SQLite."""
from datetime import date, datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.utils import parsedate_to_datetime
import logging
from urllib.parse import urlencode

import feedparser
import numpy as np
import pandas as pd
import requests

from .database import DEFAULT_DB_PATH, save_news, save_prices, save_observations
from .observations import session_metadata
from .sentiment import analyze_sentiment, clean_text
from .market_data import download_prices

logger = logging.getLogger(__name__)
TICKERS = ('BBCA.JK', 'BBRI.JK', 'BMRI.JK', '^JKSE', 'GC=F', 'USDIDR=X')
PRICE_UNITS = {ticker: 'IDR/share' for ticker in TICKERS}
PRICE_UNITS.update({'GC=F': 'IDR/troy ounce', '^JKSE': 'index points', 'USDIDR=X': 'IDR/USD'})
NEWS_QUERIES = {
    'BBCA.JK': '"saham BBCA" OR "Bank Central Asia"',
    'BBRI.JK': '"saham BBRI" OR "Bank Rakyat Indonesia"',
    'BMRI.JK': '"saham BMRI" OR "Bank Mandiri"',
    '^JKSE': 'IHSG',
    'GC=F': '"emas berjangka" OR "gold futures" OR "harga emas dunia"',
}


def fetch_prices(start=None, end=None, db_path=DEFAULT_DB_PATH, now=None):
    """Return stored-row counts and per-source errors; end date is exclusive.

    Defaults to three calendar years. FX is also cached. GC=F closes are
    IDR/troy ounce: (USD/troy ounce) * (IDR/USD), NOT divided by 31.1035.
    ^JKSE remains index points. No backward-fill or zero-fill is used.
    The result's units field describes prices stored under each ticker.
    """
    now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz='Asia/Jakarta')
    now = now.tz_localize('Asia/Jakarta') if now.tzinfo is None else now.tz_convert('Asia/Jakarta')
    today = now.tz_localize(None).normalize()
    # end is exclusive; include today only after the conservative IDX cutoff.
    include_today = now.weekday() < 5 and now.hour * 60 + now.minute >= 16 * 60 + 30
    end = pd.Timestamp(end).normalize() if end is not None else today + pd.Timedelta(days=int(include_today))
    start = pd.Timestamp(start).normalize() if start else end - pd.DateOffset(years=3)
    if start >= end:
        raise ValueError('start harus sebelum end')
    series, errors, metadata = {}, {}, {}
    # Independent processes avoid shared yfinance cookie/session state.
    with ThreadPoolExecutor(max_workers=3, thread_name_prefix='yahoo') as pool:
        pending = {pool.submit(download_prices, ticker, start, end): ticker for ticker in TICKERS}
        for future in as_completed(pending):
            ticker = pending[future]
            try:
                frame = future.result()
                close = _clean_close(frame)
                close = close.loc[(close.index >= start) & (close.index < end)]
                # Gold futures and FX use separate sessions/reference publication;
                # their same-day labels do not establish a completed close.
                if ticker in ('GC=F', 'USDIDR=X') or not include_today:
                    close = close.loc[close.index < today]
                if close.empty:
                    raise ValueError('Tidak ada harga pada rentang yang diminta')
                series[ticker] = close
                metadata[ticker] = dict(frame.attrs)
            except Exception as exc:
                errors[ticker] = str(exc)
                logger.warning('Harga %s gagal: %s', ticker, exc)

    counts = {}
    if series:
        aligned = pd.concat(series, axis=1, sort=True).sort_index().ffill()
        raw_gold = series.get('GC=F')
        observed = {ticker: pd.Series(close.index, index=close.index).reindex(aligned.index).ffill()
                    for ticker, close in series.items()}
        if 'GC=F' in aligned:
            if 'USDIDR=X' in aligned:
                # Fill the USD gold and FX legs separately BEFORE conversion.
                with np.errstate(over='ignore', invalid='ignore'):
                    aligned['GC=F'] *= aligned['USDIDR=X']
                metadata['GC=F']['source'] = (metadata['GC=F'].get('source', 'Yahoo Finance')
                                             + ' × ' + metadata['USDIDR=X'].get('source', 'Yahoo Finance'))
                metadata['GC=F']['source_symbol'] = 'GC=F × USD/IDR'
                metadata['GC=F']['price_basis'] = 'futures_close × ' + metadata['USDIDR=X'].get('price_basis', 'fx_close')
                # The gold observation date is the gold session, not min(gold, FX).
            else:
                aligned = aligned.drop(columns='GC=F')
                errors['GC=F'] = 'Konversi emas gagal: kurs USDIDR=X tidak tersedia'
        for ticker in aligned:
            valid = aligned[ticker].where(np.isfinite(aligned[ticker]) & (aligned[ticker] > 0)).dropna()
            if len(valid) < aligned[ticker].notna().sum():
                errors[ticker] = 'Harga hasil konversi tidak finite/positif; baris invalid tidak disimpan'
            currency = 'POINTS' if ticker == '^JKSE' else 'IDR'
            rows = [{'ticker': ticker, 'date': day.date().isoformat(),
                     'close': float(value), 'currency': currency,
                     'source': metadata[ticker].get('source', 'Yahoo Finance'),
                     'source_url': metadata[ticker].get('source_url', 'https://finance.yahoo.com/'),
                     'source_symbol': metadata[ticker].get('source_symbol', ticker),
                     'price_basis': metadata[ticker].get('price_basis', 'adjusted_close'),
                     'unit': PRICE_UNITS[ticker],
                     'observed_date': observed[ticker].loc[day].date().isoformat(),
                     'fetched_at': datetime.now(timezone.utc).isoformat()}
                    for day, value in valid.items()]
            try:
                native = []
                for day, value in valid.items():
                    if day not in series[ticker].index:
                        continue  # comparison carry, not an observation/execution
                    row = {'ticker': ticker, 'date': day.date().isoformat(), 'close': float(value),
                        'currency': currency, 'source': metadata[ticker].get('source', 'Yahoo Finance'),
                        'source_url': metadata[ticker].get('source_url', 'https://finance.yahoo.com/'),
                        'source_symbol': metadata[ticker].get('source_symbol', ticker),
                        'price_basis': metadata[ticker].get('price_basis', 'adjusted_close'),
                        'unit': PRICE_UNITS[ticker], 'observed_date': day.date().isoformat(),
                        'fetched_at': datetime.now(timezone.utc).isoformat(), 'is_observed': 1,
                        **session_metadata(ticker, day, metadata[ticker].get('source', 'Yahoo Finance'))}
                    warnings=metadata[ticker].get('provider_warnings',[])
                    if ticker=='GC=F':warnings=warnings+metadata['USDIDR=X'].get('provider_warnings',[])
                    if warnings:row['calendar_note']+='; '+'; '.join(warnings)
                    if ticker == 'GC=F':
                        fx_day = observed['USDIDR=X'].loc[day]
                        if pd.isna(fx_day) or (day-fx_day).days > 7:
                            continue  # no future or excessively stale conversion rate
                        row.update(raw_close=float(raw_gold.loc[day]), fx_rate=float(aligned.loc[day, 'USDIDR=X']),
                                   fx_date=fx_day.date().isoformat(), fx_source=metadata['USDIDR=X'].get('source', 'Yahoo Finance'),
                                   fx_status='same_day_reference' if fx_day == day else 'carried_reference')
                    native.append(row)
                save_observations(native, db_path)
                counts[ticker] = save_prices(rows, db_path)
            except Exception as exc:
                errors[ticker] = str(exc)
                logger.warning('Penyimpanan harga %s gagal: %s', ticker, exc)
    return {'saved': counts, 'errors': errors, 'units': PRICE_UNITS.copy(), 'sources': metadata}


def _clean_close(frame):
    if frame is None or frame.empty:
        raise ValueError('Respons harga kosong')
    close = pd.to_numeric(frame['Close'], errors='coerce')
    close.index = pd.to_datetime(close.index).tz_localize(None).normalize()
    close = close[~close.index.duplicated(keep='last')]
    close = close.where(np.isfinite(close) & (close > 0)).dropna()
    if close.empty:
        raise ValueError('Tidak ada harga penutupan valid')
    return close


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
                             'available_at': datetime.now(timezone.utc).isoformat(),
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
