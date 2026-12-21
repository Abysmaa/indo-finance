"""Web entry point: build frontend, then run python app.py."""
from contextlib import asynccontextmanager, suppress
import asyncio
from datetime import date
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
import pandas as pd

from src.backtester import run_backtest
from src.dashboard_data import ASSETS, Ingestion, demo_data, load_data
from src.database import DEFAULT_DB_PATH
from src.metrics import calculate_metrics
from src.quotes import QuoteService
from src.live_analysis import analyze_assets


def records(frame):
    return json.loads(frame.to_json(orient='records', date_format='iso'))


def create_app(db_path=DEFAULT_DB_PATH, auto_fetch=True):
    service = Ingestion(db_path)
    quotes = QuoteService(db_path)

    @asynccontextmanager
    async def lifespan(application):
        prices, news = load_data(db_path)
        if auto_fetch:
            # Recover partially populated caches as well as a fresh database.
            last_fetch = pd.to_datetime(prices['fetched_at'], utc=True, errors='coerce').min()
            stale = pd.isna(last_fetch) or pd.Timestamp.now(tz='UTC') - last_fetch > pd.Timedelta(hours=6)
            last_news_fetch = pd.to_datetime(news['fetched_at'], utc=True, errors='coerce').max()
            news_stale = pd.isna(last_news_fetch) or pd.Timestamp.now(tz='UTC') - last_news_fetch > pd.Timedelta(minutes=5)
            service.start(prices=stale or bool(set(ASSETS) - set(prices['ticker'])), news=news_stale)
        async def refresh_history():
            while True:
                await asyncio.sleep(300)
                cached, _ = await asyncio.to_thread(load_data, db_path)
                fetched = pd.to_datetime(cached['fetched_at'], utc=True, errors='coerce').min()
                price_stale = pd.isna(fetched) or pd.Timestamp.now(tz='UTC') - fetched > pd.Timedelta(hours=6)
                service.start(prices=price_stale, news=True)
        task = asyncio.create_task(refresh_history()) if auto_fetch else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            service.executor.shutdown(wait=False)

    api = FastAPI(title='IndoInvest Sentinel', lifespan=lifespan)

    @api.get('/api/health')
    def health():
        return {'status': 'ok'}

    @api.get('/api/status')
    def status():
        return service.status()

    @api.get('/api/quotes')
    def latest_quotes():
        return quotes.snapshot()

    @api.get('/api/analysis')
    def latest_analysis():
        quote_snapshot = quotes.snapshot()
        prices, news = load_data(db_path)
        result = analyze_assets(prices, news, quote_snapshot)
        result['ingestion'] = service.status()
        result['quote_checked_at'] = quote_snapshot['checked_at']
        return result

    @api.post('/api/refresh', status_code=202)
    def refresh():
        service.start()
        return {'message': 'Pembaruan data dimulai', 'jobs': service.status()}

    @api.get('/api/dashboard')
    def dashboard(ticker: str = 'BBCA.JK', start: date | None = None,
                  end: date | None = None, mode: str = Query('market', pattern='^(market|demo)$'),
                  risk_free: float = Query(.06, ge=0, le=.15),
                  sma: int = Query(20, ge=2, le=100), window: int = Query(7, ge=1, le=30),
                  threshold: float = Query(.1, ge=0, le=1)):
        if ticker not in ASSETS:
            raise HTTPException(422, 'Ticker tidak dikenal')
        end_day = pd.Timestamp(end or date.today())
        start_day = pd.Timestamp(start) if start else end_day - pd.DateOffset(years=3)
        if start_day > end_day:
            raise HTTPException(422, 'Tanggal awal harus sebelum atau sama dengan tanggal akhir')
        prices, news = load_data(db_path)
        demo = mode == 'demo' or prices.empty
        if demo:
            prices, news = demo_data()
        last_date = prices['date'].max()
        period_prices = prices[prices['date'].between(start_day, end_day)]
        period_news = news[news['day'].between(start_day, end_day)]
        selected_prices = period_prices[period_prices['ticker'] == ticker]
        selected_news = period_news[period_news['ticker'] == ticker]
        history = news[(news['ticker'] == ticker) & (news['day'] <= end_day)]
        metrics = [{'ticker': asset, **calculate_metrics(group, risk_free)}
                   for asset, group in period_prices.groupby('ticker')]
        source_rows = []
        if not demo:
            for (asset, provider, basis), group in prices.groupby(['ticker', 'source', 'price_basis']):
                latest = group.sort_values('date').iloc[-1]
                source_rows.append({'ticker': asset, 'source': provider, 'price_basis': basis,
                                    'source_url': latest['source_url'], 'unit': latest['unit'],
                                    'from': group['date'].min().date().isoformat(),
                                    'to': latest['date'].date().isoformat(),
                                    'observed_date': latest['observed_date'],
                                    'fetched_at': latest['fetched_at']})
        wide = period_prices.pivot(index='date', columns='ticker', values='close').sort_index().ffill().dropna()
        if not wide.empty:
            wide = wide / wide.iloc[0] * 100
        try:
            result = run_backtest(selected_prices, history, sma_period=sma,
                                  sentiment_window=window, buy_threshold=threshold, sell_threshold=-threshold)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        articles = selected_news.sort_values('published_at', ascending=False)
        return {'demo': demo, 'requested_mode': mode, 'assets': ASSETS,
                'ticker': ticker, 'last_date': last_date.date().isoformat() if pd.notna(last_date) else None,
                'missing_assets': sorted(set(ASSETS) - set(prices['ticker'])),
                'metrics': metrics, 'normalized': records(wide.rename_axis('date').reset_index()),
                'sources': source_rows,
                'curve': records(result['curve'].rename_axis('date').reset_index()),
                'news': records(articles[['title', 'description', 'source', 'url', 'published_at', 'day', 'score', 'label']]),
                'news_count': len(period_news), 'price_count': len(period_prices),
                'summary': result['summary'], 'trades': records(result['trades']), 'status': service.status()}

    build = Path(__file__).resolve().parent / 'frontend' / 'dist'
    if build.exists():
        api.mount('/', StaticFiles(directory=build, html=True), name='frontend')
    else:
        @api.get('/', response_class=HTMLResponse)
        def missing_build():
            return '<h1>Frontend belum dibangun</h1><p>Jalankan npm.cmd install lalu npm.cmd run build di folder frontend, kemudian restart python app.py.</p>'
    return api


app = create_app()

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='127.0.0.1', port=8000)
