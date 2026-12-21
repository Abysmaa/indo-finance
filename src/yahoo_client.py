"""Bounded Yahoo acquisition: isolated yfinance, then Yahoo chart failover."""
from datetime import timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import quote, urlsplit

import numpy as np
import pandas as pd
from curl_cffi import requests as yahoo_requests

HOSTS = ('query1.finance.yahoo.com', 'query2.finance.yahoo.com')


def proxy_settings():
    value = os.environ.get('YAHOO_PROXY', '').strip()
    if not value:
        return None
    if urlsplit(value).scheme not in ('http', 'https', 'socks5', 'socks5h'):
        raise ValueError('YAHOO_PROXY harus URL http/https/socks5/socks5h')
    return {'http': value, 'https': value}


def yfinance_download(ticker, start, end):
    """A hard process deadline also covers yfinance's hidden cookie requests."""
    try:
        completed = subprocess.run(
            [sys.executable, '-m', 'src.yahoo_worker', ticker, str(start.date()), str(end.date())],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True,
            encoding='utf-8', timeout=20, check=False,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError('yfinance melewati batas 20 detik (termasuk cookie/crumb)') from exc
    if completed.returncode:
        raise ValueError('yfinance tidak mengembalikan harga valid')
    payload = json.loads(completed.stdout)
    return pd.DataFrame({'Close': payload['close']}, index=pd.to_datetime(payload['dates']))


def parse_chart(payload, ticker):
    chart = payload.get('chart', {})
    if chart.get('error') or not chart.get('result'):
        raise ValueError('Yahoo chart tidak mengembalikan histori')
    result = chart['result'][0]
    meta = result.get('meta', {})
    if meta.get('symbol', '').upper() != ticker.upper():
        raise ValueError('Simbol respons Yahoo tidak cocok')
    indicators = result.get('indicators', {})
    adjusted = indicators.get('adjclose')
    # Require adjusted closes, consistent with auto_adjust=True in yfinance.
    if not adjusted:
        raise ValueError('Adjusted close Yahoo tidak tersedia')
    values = adjusted[0].get('adjclose', [])
    stamps = result.get('timestamp', [])
    if len(values) != len(stamps) or not stamps:
        raise ValueError('Tanggal dan harga Yahoo tidak lengkap')
    dates = pd.to_datetime(stamps, unit='s', utc=True)
    dates = dates.tz_convert(meta.get('exchangeTimezoneName', 'UTC')).tz_localize(None).normalize()
    frame = pd.DataFrame({'Close': pd.to_numeric(pd.Series(values), errors='coerce').to_numpy()}, index=dates)
    frame = frame[np.isfinite(frame['Close']) & (frame['Close'] > 0)]
    if frame.empty:
        raise ValueError('Yahoo chart tidak memiliki adjusted close valid')
    return frame


def download_prices(ticker, start, end):
    """No synthetic prices, no third-party market data, and no TLS bypass.

    At most one 20s yfinance process plus two rounds of chart host failover.
    Proxy is read from YAHOO_PROXY (optional) and never returned in errors.
    """
    proxies = proxy_settings()
    try:
        frame = yfinance_download(ticker, start, end)
        if frame is not None and not frame.empty:
            return frame
    except (OSError, ValueError, KeyError, TimeoutError, json.JSONDecodeError):
        pass
    params = {'period1': int(start.tz_localize(timezone.utc).timestamp()),
              'period2': int(end.tz_localize(timezone.utc).timestamp()),
              'interval': '1d', 'events': 'div,splits'}
    failures = []
    with yahoo_requests.Session(impersonate='chrome') as session:
        for attempt in range(2):
            for host in HOSTS:
                try:
                    response = session.get(f'https://{host}/v8/finance/chart/{quote(ticker, safe="")}',
                                           params=params, timeout=8, proxies=proxies,
                                           headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'})
                    if response.status_code == 429:
                        # Respect throttling: don't hammer the other host.
                        raise RuntimeError('Yahoo membatasi permintaan (HTTP 429); coba lagi nanti')
                    response.raise_for_status()
                    return parse_chart(response.json(), ticker)
                except (yahoo_requests.exceptions.RequestException, ValueError, KeyError, TypeError) as exc:
                    # Never echo proxy credentials or raw response bodies.
                    status = getattr(getattr(exc, 'response', None), 'status_code', None)
                    failures.append(f'{host}: HTTP {status}' if status else f'{host}: {type(exc).__name__}')
            if attempt == 0:
                time.sleep(1)
    raise ConnectionError('Yahoo tidak terjangkau setelah retry dan failover. '
                          'Periksa koneksi/VPN atau atur YAHOO_PROXY. ' + '; '.join(failures[-2:]))
