"""Public daily market archives and ECB reference FX; no synthetic fallback."""
import os
from pathlib import Path
from threading import Lock
import time
from uuid import uuid4

import numpy as np
import pandas as pd
import requests

from .database import DEFAULT_DB_PATH

ARCHIVE = 'https://dataset.aethereal.top'
CACHE_DIR = DEFAULT_DB_PATH.parent / 'provider_cache'
_locks = {key: Lock() for key in ('idx-stock-prices', 'global-indices', 'commodity-prices', 'fx-rates')}
DATASETS = {
    'BBCA.JK': ('idx-stock-prices', 'ticker', 'BBCA', 'adj_close', 'adjusted_close'),
    'BBRI.JK': ('idx-stock-prices', 'ticker', 'BBRI', 'adj_close', 'adjusted_close'),
    'BMRI.JK': ('idx-stock-prices', 'ticker', 'BMRI', 'adj_close', 'adjusted_close'),
    '^JKSE': ('global-indices', 'symbol', '^JKSE', 'close', 'index_close'),
    'GC=F': ('commodity-prices', 'symbol', 'GC=F', 'close', 'futures_close'),
    'USDIDR=X': ('fx-rates', 'symbol', 'IDR=X', 'close', 'fx_close'),
}


def archive_file(dataset, cache_dir=CACHE_DIR):
    """Share one download across ticker threads; atomic disk cache for six hours.

    Enforce a size/deadline limit. A failed download never replaces a good file.
    Expired files aren't silently returned as a successful network refresh.
    """
    directory = Path(cache_dir)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f'{dataset}.csv'
    with _locks[dataset]:
        if target.exists():
            now = pd.Timestamp.now(tz='Asia/Jakarta')
            modified = pd.Timestamp(target.stat().st_mtime, unit='s', tz='UTC').tz_convert('Asia/Jakarta')
            post_close = dataset in ('idx-stock-prices','global-indices') and now.weekday() < 5 and (now.hour,now.minute) >= (16,30)
            cutoff = now.normalize() + pd.Timedelta(hours=16,minutes=30)
            # Don't reuse a pre-close archive; after close retry at most every 30 minutes.
            max_age = 1800 if post_close else 6 * 3600
            if time.time()-target.stat().st_mtime < max_age and (not post_close or modified >= cutoff):
                return target
        temporary = directory / f'.{dataset}-{uuid4().hex}.tmp'
        try:
            started, size = time.monotonic(), 0
            with requests.get(f'{ARCHIVE}/files/{dataset}.csv', timeout=(5, 15), stream=True) as response:
                response.raise_for_status()
                with temporary.open('wb') as output:
                    for chunk in response.iter_content(128 * 1024):
                        size += len(chunk)
                        if size > 80 * 1024 * 1024 or time.monotonic() - started > 60:
                            raise ValueError('Arsip melewati batas ukuran/waktu unduh')
                        output.write(chunk)
            # A 200 HTML error page must never become a valid cached dataset.
            columns = pd.read_csv(temporary, nrows=0).columns
            if 'date' not in columns or 'close' not in columns:
                raise ValueError('Format arsip harga tidak valid')
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        return target


def archive_prices(ticker, start, end):
    dataset, symbol_column, symbol, value_column, basis = DATASETS[ticker]
    path = archive_file(dataset)
    pieces = []
    for chunk in pd.read_csv(path, usecols=['date', symbol_column, value_column], chunksize=50_000):
        selected = chunk[chunk[symbol_column] == symbol].copy()
        dates = pd.to_datetime(selected['date'], errors='coerce')
        selected = selected.loc[dates.between(start, end - pd.Timedelta(days=1))]
        if not selected.empty:
            pieces.append(selected)
    if not pieces:
        raise ValueError(f'Arsip {dataset} tidak memiliki {symbol} pada rentang ini')
    selected = pd.concat(pieces)
    frame = pd.DataFrame({'Close': pd.to_numeric(selected[value_column], errors='coerce').to_numpy()},
                         index=pd.to_datetime(selected['date']))
    frame = frame[np.isfinite(frame['Close']) & (frame['Close'] > 0)]
    frame = frame[~frame.index.duplicated(keep='last')].sort_index()
    if frame.empty:
        raise ValueError('Arsip tidak memiliki harga valid')
    frame.attrs.update(source='Aethereal (mirror Yahoo Finance)',
                       source_url=f'{ARCHIVE}/datasets/{dataset}', source_symbol=symbol,
                       price_basis=basis)
    return frame


def frankfurter_prices(start, end):
    until = end - pd.Timedelta(days=1)
    url = f'https://api.frankfurter.dev/v1/{start.date()}..{until.date()}'
    response = requests.get(url, params={'base': 'USD', 'symbols': 'IDR'}, timeout=(5, 15))
    response.raise_for_status()
    payload = response.json()
    if payload.get('base') != 'USD' or payload.get('amount') != 1:
        raise ValueError('Basis kurs Frankfurter tidak cocok')
    rates = payload.get('rates', {})
    frame = pd.DataFrame({'Close': [rate.get('IDR') for rate in rates.values()]},
                         index=pd.to_datetime(list(rates)))
    values = pd.to_numeric(frame['Close'], errors='coerce')
    frame['Close'] = values
    frame = frame[np.isfinite(values) & (values > 0)]
    frame = frame.loc[(frame.index >= start) & (frame.index < end)].sort_index()
    if frame.empty:
        raise ValueError('Kurs USD/IDR Frankfurter kosong')
    frame.attrs.update(source='Frankfurter (ECB reference)', source_url='https://frankfurter.dev/v1/',
                       source_symbol='USD/IDR', price_basis='reference_fx_rate')
    return frame


def alternative_prices(ticker, start, end):
    if ticker == 'USDIDR=X':
        try:
            return frankfurter_prices(start, end)
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            frame=archive_prices(ticker, start, end)
            frame.attrs['provider_warnings']=[f'Frankfurter unavailable ({type(exc).__name__}); archive FX fallback used']
            return frame
    return archive_prices(ticker, start, end)
