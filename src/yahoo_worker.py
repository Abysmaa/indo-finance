"""Private subprocess entry point; a hung Yahoo cookie request can be terminated."""
import json
import os
import sys

import numpy as np
import yfinance as yf
from curl_cffi import requests


def main():
    ticker, start, end = sys.argv[1:4]
    proxy = os.environ.get('YAHOO_PROXY', '').strip() or None
    with requests.Session(impersonate='chrome', proxy=proxy) as session:
        frame = yf.download(ticker, start=start, end=end, interval='1d', auto_adjust=True,
                            progress=False, threads=False, multi_level_index=False,
                            timeout=7, session=session)
    if frame is None or frame.empty:
        raise ValueError('Harga kosong')
    close = frame['Close']
    close = close.where(np.isfinite(close) & (close > 0)).dropna()
    if close.empty:
        raise ValueError('Harga tidak valid')
    print(json.dumps({'dates': [str(day.date()) for day in close.index],
                      'close': close.tolist()}, allow_nan=False))


if __name__ == '__main__':
    main()
