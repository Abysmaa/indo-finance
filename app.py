"""IndoInvest Sentinel web/API entrypoint. Explicit offline demo: INDOINVEST_DEMO=1."""
import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import date
import hmac
import json
import math
import os
from pathlib import Path
import time

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
import pandas as pd

from src.backtester import run_backtest
from src.dashboard_data import ASSETS, Ingestion, demo_data, load_data
from src.database import DEFAULT_DB_PATH, get_connection
from src.exports import csv_text
from src.live_analysis import analyze_assets
from src.metrics import calculate_metrics
from src.observations import comparison_prices
from src.portfolio import period_performance, benchmark_comparison, correlations, drawdowns, coverage, insights, strategy_research
from src.quotes import QuoteService
from src.sentiment import MODEL_VERSION


def records(frame):
    return json.loads(frame.to_json(orient='records', date_format='iso'))


def finite_json(value):
    """Represent undefined numerical results as JSON null, including nested research."""
    if isinstance(value, float) and not math.isfinite(value): return None
    if isinstance(value, dict): return {key: finite_json(item) for key,item in value.items()}
    if isinstance(value, (list, tuple)): return [finite_json(item) for item in value]
    return value


def create_app(db_path=DEFAULT_DB_PATH, auto_fetch=True, demo_only=False, allow_refresh=True):
    service, quotes = Ingestion(db_path), QuoteService(db_path)
    auto_fetch = auto_fetch and not demo_only
    demo_prices, demo_news = demo_data()
    last_refresh = [None]
    mode_clock = pd.Timestamp('2026-01-01T00:00:00Z') if demo_only else None

    @asynccontextmanager
    async def lifespan(application):
        prices, news = load_data(db_path)
        if auto_fetch:
            fetched = pd.to_datetime(prices['fetched_at'], utc=True, errors='coerce').min()
            news_at = pd.to_datetime(news['fetched_at'], utc=True, errors='coerce').max()
            service.start(prices=pd.isna(fetched) or pd.Timestamp.now(tz='UTC')-fetched>pd.Timedelta(hours=6)
                          or bool(set(ASSETS)-set(prices.ticker)),
                          news=pd.isna(news_at) or pd.Timestamp.now(tz='UTC')-news_at>pd.Timedelta(minutes=5))
        async def refresh_history():
            while True:
                await asyncio.sleep(300)
                try:
                    cached,_ = await asyncio.to_thread(load_data,db_path)
                    fetched = pd.to_datetime(cached['fetched_at'],utc=True,errors='coerce').min()
                    service.start(prices=pd.isna(fetched) or pd.Timestamp.now(tz='UTC')-fetched>pd.Timedelta(hours=6),news=True)
                except Exception:
                    # Keep scheduler alive after a temporary SQLite/filesystem error.
                    import logging
                    logging.getLogger(__name__).exception('Scheduled refresh failed; retry on next interval')
        task=asyncio.create_task(refresh_history()) if auto_fetch else None
        try: yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError): await task
            service.executor.shutdown(wait=False)

    api=FastAPI(title='IndoInvest Sentinel — Market Analytics & Risk Intelligence',version='0.2.0',lifespan=lifespan)

    def snapshot():
        if not demo_only: return quotes.snapshot()
        rows=[]
        for ticker,group in demo_prices.groupby('ticker'):
            row=group.sort_values('date').iloc[-1]
            rows.append({'ticker':ticker,'price':float(row.close),'as_of':row.observed_date,
                         'fetched_at':'2026-01-01T00:00:00Z','precision':'date','source':'SYNTHETIC DEMO seed 42',
                         'unit':row.unit,'status':'synthetic_demo','basis':'synthetic_close','error':None})
        return {'quotes':rows,'checked_at':'2026-01-01T00:00:00Z','refresh_seconds':60,'realtime_verified':False,'demo':True}

    @api.get('/api/config')
    def config():
        return {'demo_only':demo_only,'demo_start':'2023-02-08','demo_end':'2025-12-31',
                'refresh_enabled':bool(allow_refresh and not demo_only),'model_version':MODEL_VERSION,
                'release_status':'candidate; human sentiment evaluation pending'}

    @api.get('/api/health')
    def health(): return {'status':'ok'}

    @api.get('/api/status')
    def status(): return service.status()

    @api.get('/api/quotes')
    def latest_quotes(): return snapshot()

    @api.get('/api/analysis')
    def latest_analysis():
        quote_snapshot=snapshot()
        prices,news=(demo_prices,demo_news) if demo_only else load_data(db_path)
        result=analyze_assets(prices,news,quote_snapshot,now=mode_clock)
        result.update(ingestion=service.status(),quote_checked_at=quote_snapshot['checked_at'],
                      demo=demo_only,model_version=MODEL_VERSION)
        return result

    @api.post('/api/refresh',status_code=202)
    def refresh(request:Request):
        if demo_only or not allow_refresh: raise HTTPException(403,'Network refresh disabled in this deployment')
        token=os.environ.get('INDOINVEST_REFRESH_TOKEN')
        if token and not hmac.compare_digest(request.headers.get('authorization',''),f'Bearer {token}'):
            raise HTTPException(401,'Refresh authorization required')
        if last_refresh[0] is not None and time.monotonic()-last_refresh[0]<60:
            raise HTTPException(429,'Refresh limited to once per minute',headers={'Retry-After':'60'})
        last_refresh[0]=time.monotonic();service.start()
        return {'message':'Pembaruan data dimulai','jobs':service.status()}

    @api.get('/api/dashboard')
    def dashboard(ticker:str='BBCA.JK',start:date|None=None,end:date|None=None,
                  mode:str=Query('market',pattern='^(market|demo)$'),risk_free:float=Query(.06,ge=0,le=.15),
                  sma:int=Query(20,ge=2,le=100),window:int=Query(7,ge=1,le=30),
                  threshold:float=Query(.1,ge=0,le=1),fee_bps:float=Query(10,ge=0,le=500),
                  slippage_bps:float=Query(5,ge=0,le=500),min_news_days:int=Query(5,ge=1,le=60)):
        if ticker not in ASSETS: raise HTTPException(422,'Unknown asset; USD/IDR is conversion data only')
        end_day=pd.Timestamp(end or ('2025-12-31' if demo_only else date.today()))
        start_day=pd.Timestamp(start) if start else end_day-pd.DateOffset(years=3)
        if start_day>end_day: raise HTTPException(422,'Start must be <= end')
        if (end_day-start_day).days>7305: raise HTTPException(422,'Choose a range of at most 20 years')
        demo=demo_only or mode=='demo'
        prices,news=(demo_prices.copy(),demo_news.copy()) if demo else load_data(db_path)
        # No implicit synthetic substitution for an empty market cache.
        last_date=prices.date.max()
        selected=prices[prices.date.between(start_day,end_day)]
        selected_news=news[news.day.between(start_day,end_day)]
        asset_prices=selected[selected.ticker==ticker]
        asset_news=selected_news[selected_news.ticker==ticker]
        history=news[(news.ticker==ticker)&(news.day<=end_day)]
        parameters={'sma_period':sma,'sentiment_window':window,'buy_threshold':threshold,'sell_threshold':-threshold,
                    'fee_bps':fee_bps,'slippage_bps':slippage_bps,'min_news_days':min_news_days,'risk_free_rate':risk_free}
        try:
            result=run_backtest(asset_prices,history,**parameters)
            research=strategy_research(asset_prices,history,**parameters)
        except ValueError as exc: raise HTTPException(422,str(exc)) from exc
        wide=comparison_prices(selected).dropna()
        if not wide.empty: wide=wide/wide.iloc[0]*100
        timeline,episodes=drawdowns(selected)
        mode_name='demo' if demo else 'market'
        frames={'monthly':period_performance(selected,start_day,end_day),'yearly':period_performance(selected,start_day,end_day,'Y'),
                'benchmark':benchmark_comparison(selected),'correlation':correlations(selected),
                'drawdown':timeline,'drawdown_episodes':episodes,'coverage':coverage(selected,start_day,end_day)}
        source_rows=[]
        for (asset,provider,basis),group in prices.groupby(['ticker','source','price_basis']):
            latest=group.sort_values('date').iloc[-1]
            source_rows.append({'ticker':asset,'source':provider,'price_basis':basis,'source_url':latest.source_url,
                                'unit':latest.unit,'from':group.date.min().date().isoformat(),'to':latest.date.date().isoformat(),
                                'observed_date':latest.observed_date,'fetched_at':latest.fetched_at,
                                'fx_date':latest.get('fx_date'),'fx_source':latest.get('fx_source'),
                                'fx_status':latest.get('fx_status'),'calendar_note':latest.get('calendar_note')})
        metrics=[{'ticker':asset,**calculate_metrics(group,risk_free)} for asset,group in selected.groupby('ticker')]
        return finite_json({'demo':demo,'source_mode':mode_name,'requested_mode':mode,'assets':ASSETS,'ticker':ticker,
            'period_start':start_day.date().isoformat(),'period_end':end_day.date().isoformat(),
            'last_date':last_date.date().isoformat() if pd.notna(last_date) else None,
            'missing_assets':sorted(set(ASSETS)-set(prices.ticker)),'metrics':metrics,
            'normalized':records(wide.rename_axis('date').reset_index()),'asset_prices':records(asset_prices[['date','close']]),
            'sources':source_rows,'curve':records(result['curve'].rename_axis('date').reset_index()),
            'news':records(asset_news.sort_values('published_at',ascending=False)[['title','description','source','url','published_at','day','score','label','model_version']]),
            'news_count':len(selected_news),'price_count':len(selected),'summary':result['summary'],
            'trades':records(result['trades']),'baseline_trades':records(result['baseline_trades']),
            'strategy_methodology':result['methodology'],'research':research,
            'insights':insights(selected,selected_news,mode_name),'model_version':MODEL_VERSION,
            'status':service.status(),**{name:records(frame) for name,frame in frames.items()}})

    @api.get('/api/export/{kind}')
    def export(kind:str,data=Depends(dashboard)):
        allowed=('metrics','monthly','yearly','correlation','benchmark','drawdown','drawdown_episodes','trades','baseline_trades','coverage')
        if kind not in allowed: raise HTTPException(404,'Unknown export')
        frame=pd.DataFrame(data[kind])
        if frame.empty: frame=pd.DataFrame(columns={'trades':['signal_date','execution_date','action','price','qty','fee','cash','position_qty']}.get(kind,['ticker','value']))
        if kind in ('trades','baseline_trades'):
            frame['ticker']=data['ticker']
            frame['price_unit']=next((r['unit'] for r in data['sources'] if r['ticker']==data['ticker']),'unknown')
            frame['fee_currency']='IDR';frame['qty_model']='fractional research proxy'
        text=csv_text(frame,'SYNTHETIC_DEMO_SEED_42' if data['demo'] else 'market',data['period_start'],data['period_end'])
        return Response(text,media_type='text/csv; charset=utf-8',headers={'Content-Disposition':f'attachment; filename="{data["source_mode"]}-{kind}.csv"'})

    build=Path(__file__).resolve().parent/'frontend'/'dist'
    if build.exists(): api.mount('/',StaticFiles(directory=build,html=True),name='frontend')
    else:
        @api.get('/',response_class=HTMLResponse)
        def missing_build(): return '<h1>Build frontend first</h1><p>cd frontend; npm ci; npm run build</p>'
    return api


_demo=os.environ.get('INDOINVEST_DEMO','0')=='1'
_host=os.environ.get('HOST','127.0.0.1')
_public=_host not in ('127.0.0.1','localhost','::1')
app=create_app(demo_only=_demo,auto_fetch=os.environ.get('INDOINVEST_NETWORK','1')=='1',
               allow_refresh=os.environ.get('INDOINVEST_ALLOW_REFRESH','0' if _public else '1')=='1')

if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host=_host,port=int(os.environ.get('PORT','8000')),workers=1,
                limit_concurrency=32,timeout_keep_alive=5)
