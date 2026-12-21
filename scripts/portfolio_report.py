"""Read-only reproducible portfolio evidence. --demo never downloads market data."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import pandas as pd
from src.dashboard_data import demo_data, ASSETS
from src.database import init_db, save_observations, save_news
from src.exports import csv_text
from src.metrics import calculate_metrics
from src.portfolio import period_performance, benchmark_comparison, correlations, drawdowns, coverage, insights, strategy_research

ROOT=Path(__file__).resolve().parents[1]


def to_records(frame):
    return json.loads(frame.to_json(orient='records',date_format='iso'))


def run_sql(db_path,start,end,as_of):
    # The input database is opened read-only; SQL source files contain no mutations.
    with closing(sqlite3.connect(Path(db_path).resolve().as_uri()+'?mode=ro',uri=True)) as conn:
        conn.execute('PRAGMA query_only=ON')
        return {path.stem:pd.read_sql_query(path.read_text(encoding='utf-8'),conn,params={'start':start,'end':end,'as_of':as_of}) for path in sorted((ROOT/'sql').glob('*.sql'))}


def generate(prices,news,start,end,mode):
    prices=prices[prices['date'].between(pd.Timestamp(start),pd.Timestamp(end))]
    dated=pd.to_datetime(news['published_at'],utc=True,errors='coerce').dt.tz_convert('Asia/Jakarta').dt.tz_localize(None).dt.normalize()
    selected=news[dated.between(pd.Timestamp(start),pd.Timestamp(end))]
    metrics=pd.DataFrame([{'ticker':ticker,**calculate_metrics(group)} for ticker,group in prices.groupby('ticker')])
    timeline,episodes=drawdowns(prices)
    frames={'metrics':metrics,'monthly':period_performance(prices,start,end),
            'yearly':period_performance(prices,start,end,'Y'),'benchmark':benchmark_comparison(prices),
            'correlation':correlations(prices),'drawdown':timeline,'drawdown_episodes':episodes,'coverage':coverage(prices,start,end)}
    from src.backtester import run_backtest
    ledgers=[];summary=[]
    for ticker in ASSETS:
        result=run_backtest(prices[prices.ticker==ticker],news[news.ticker==ticker])
        for name in ('trades','baseline_trades'):
            ledger=result[name].copy();ledger['ticker']=ticker
            ledger['price_unit']='IDR/troy ounce' if ticker=='GC=F' else 'index points' if ticker=='^JKSE' else 'IDR/share'
            ledger['fee_currency']='IDR';ledger['qty_model']='fractional research proxy';ledgers.append(ledger)
        summary.append({'ticker':ticker,'summary':result['summary'],'methodology':result['methodology']})
    frames['ledger']=pd.concat(ledgers,ignore_index=True)
    return frames,{'mode':mode,'period_start':start,'period_end':end,'insights':insights(prices,selected,mode),
                   'strategy':summary,'release_status':'candidate; human sentiment evaluation pending'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--demo',action='store_true');source.add_argument('--db',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--start',default='2023-02-08');parser.add_argument('--end',default='2025-12-31')
    args=parser.parse_args()
    if args.start>args.end:parser.error('start must be <= end')
    with TemporaryDirectory() as temporary:
        if args.demo:
            prices,news=demo_data();path=Path(temporary)/'demo.db';init_db(path)
            rows=prices.to_dict('records')
            for row in rows:row['date']=row['date'].date().isoformat();row['raw_close']=row['close']
            save_observations(rows,path)
            news_rows=news.to_dict('records')
            for row in news_rows:
                row['published_at']=row['published_at'].isoformat();row['available_at']=row['available_at'].isoformat()
                row['url']='https://example.invalid/synthetic/'+row['ticker']+'/'+row['day'].date().isoformat()
            save_news(news_rows,path)
            mode='SYNTHETIC_DEMO_SEED_42'
        else:
            path=args.db
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
                prices=pd.read_sql_query('SELECT * FROM price_observations',conn)
                news=pd.read_sql_query('SELECT * FROM news_sentiment',conn)
            prices['date']=pd.to_datetime(prices['date']);mode='market'
        frames,report=generate(prices,news,args.start,args.end,'demo' if args.demo else 'market')
        report['mode']=mode
        frames.update(run_sql(path,args.start,args.end,'2026-01-01' if args.demo else str(pd.Timestamp.today().date())))
        args.output.mkdir(parents=True,exist_ok=True)
        for name,frame in frames.items():
            (args.output/(name+'.csv')).write_text(csv_text(frame,mode,args.start,args.end),encoding='utf-8')
        (args.output/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
        (args.output/'README.md').write_text('# '+('SYNTHETIC DEMO' if args.demo else 'Market cache')+' report\n\n'+
            '\n'.join('- '+item for item in report['insights'])+'\n\nSee CSV mode/unit/date columns. No return is an investment recommendation.\n',encoding='utf-8')
        print(json.dumps({'mode':mode,'files':len(frames)+2,'output':str(args.output),'observations':len(prices)},indent=2))


if __name__=='__main__':main()
