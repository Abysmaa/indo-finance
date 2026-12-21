"""Timestamped factual summaries; quote prices never enter daily indicators."""
import numpy as np
import pandas as pd

from .dashboard_data import ASSETS
from .metrics import prepare_prices


def analyze_assets(prices, news, quote_snapshot, now=None):
    now = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz='UTC')
    now = now.tz_localize('UTC') if now.tzinfo is None else now.tz_convert('UTC')
    quotes = {q['ticker']: q for q in quote_snapshot.get('quotes', [])}
    result = []
    for ticker, name in ASSETS.items():
        group = prices[prices['ticker'] == ticker]
        close = prepare_prices(group)
        last = float(close.iloc[-1]) if not close.empty else None
        sma = float(close.tail(20).mean()) if len(close) >= 20 else None
        if sma is not None and not np.isfinite(sma):
            sma = None
        trend = 'Belum cukup histori' if sma is None else 'Di atas SMA20' if last > sma else 'Di bawah SMA20' if last < sma else 'Setara SMA20'
        dated = pd.to_datetime(news['published_at'], utc=True, errors='coerce')
        raw_available=news.get('available_at',news.get('fetched_at',news['published_at']))
        if 'fetched_at' in news:raw_available=raw_available.fillna(news['fetched_at'])
        available = pd.to_datetime(raw_available,utc=True,errors='coerce')
        recent = news[(news['ticker'] == ticker) & dated.between(now - pd.Timedelta(hours=24), now) & available.le(now)].copy()
        scores = pd.to_numeric(recent['score'], errors='coerce')
        recent = recent[np.isfinite(scores) & scores.between(-1, 1)]
        sentiment = float(pd.to_numeric(recent['score']).mean()) if not recent.empty else None
        label = 'Belum ada berita 24 jam' if sentiment is None else 'Positif' if sentiment > 0 else 'Negatif' if sentiment < 0 else 'Netral'
        headlines = recent.sort_values('published_at', ascending=False).head(3)
        observed = None
        if not group.empty:
            latest = group.sort_values('date').iloc[-1]
            observed = latest.get('observed_date')
            if pd.isna(observed):
                observed = latest['date'].date().isoformat()
        result.append({'ticker': ticker, 'name': name, 'quote': quotes.get(ticker),
                       'daily_close': last, 'daily_observed_date': observed,
                       'sma20': sma, 'trend': trend, 'indicator_basis': '20 bar histori harian adjusted/konversi IDR',
                       'news_count_24h': len(recent), 'sentiment_24h': sentiment, 'sentiment_label': label,
                       'news_model_versions': recent['model_version'].fillna('unknown legacy').value_counts().to_dict() if 'model_version' in recent else {'unknown legacy':len(recent)},
                       'news_as_of': str(headlines['published_at'].max()) if not headlines.empty else None,
                       'headlines': [{'title': row['title'], 'url': row['url'], 'source': row['source'],
                                      'published_at': str(row['published_at'])} for _, row in headlines.iterrows()],
                       'summary': f'{trend} berdasarkan histori harian. {len(recent)} berita dalam 24 jam; {label.lower()}.'})
    return {'generated_at': now.isoformat(), 'realtime_verified': False,
            'refresh_seconds': 60, 'news_refresh_seconds': 300, 'assets': result}
