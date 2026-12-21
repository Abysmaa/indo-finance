"""Independent hand-calculated fixtures for the portfolio release methodology."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from app import create_app, finite_json
from scripts.evaluate_sentiment import classification_report,grouped_split
from scripts.portfolio_report import run_sql
from src.backtester import run_backtest
from src.database import init_db,save_observations,save_news,get_connection
from src.dashboard_data import demo_data
from src.exports import csv_text
from src.metrics import calculate_metrics
from src.observations import observed_frame
from src.portfolio import period_performance,benchmark_comparison,correlations,drawdowns
from src.sentiment import analyze_sentiment,MODEL_VERSION


def fixture_frame(ticker,dates,values,verified=1):
    rows=[]
    for day,value in zip(pd.to_datetime(dates),values):
        rows.append({'ticker':ticker,'date':day,'observed_date':day.date().isoformat(),'close':value,
                     'currency':'IDR','source':'Synthetic test fixture','source_url':'','source_symbol':ticker,
                     'unit':'IDR/share','price_basis':'synthetic_adjusted_close','fetched_at':'2026-12-01T00:00:00Z',
                     'is_observed':1,'session_verified':verified,'calendar_note':'synthetic fixture',
                     'session_close_at':(day+pd.Timedelta(hours=16,minutes=30)).tz_localize('Asia/Jakarta').tz_convert('UTC').isoformat() if verified else None})
    return pd.DataFrame(rows)


class ReleaseMethodologyTests(unittest.TestCase):
    def test_nested_nonfinite_results_are_json_null(self):
        import json
        result=finite_json({'research':[{'value':float('nan'),'cost':float('inf'),'valid':2.0}]})
        self.assertEqual(result,{'research':[{'value':None,'cost':None,'valid':2.0}]})
        json.dumps(result,allow_nan=False)
    def test_evaluation_chronology_and_group_leakage(self):
        # Engineering fixtures only, never claimed as human annotations.
        rows=[]
        for i in range(30):
            rows.append({'id':str(i),'text':f'Unique{i} financial{i} fixture{i} context{i} item{i}',
                'instrument':'BBCA.JK','label':['Positif','Netral','Negatif'][i%3],
                'group_id':str(i),'published_at':f'2025-01-{i+1:02d}T00:00:00Z',
                'annotator':'fixture','adjudicator':'fixture','status':'adjudicated',
                'permission':'repository-authored synthetic engineering fixture','source_url':'https://example.invalid'})
        frame=pd.DataFrame(rows)
        split,manifest=grouped_split(frame)
        self.assertEqual(split.groupby('split').size().to_dict(),{'train':18,'validation':6,'test':6})
        self.assertLess(split[split.split=='train'].published_at.max(),split[split.split=='validation'].published_at.min())
        frame.loc[18,'group_id']='17'
        split,manifest=grouped_split(frame)
        self.assertEqual(manifest['cross_boundary_groups_excluded'],1)
        self.assertNotIn('17',split.group_id.values)
        frame.loc[19,'text']=frame.loc[0,'text']
        with self.assertRaisesRegex(ValueError,'Near-duplicate'):grouped_split(frame)

    def test_yearly_incomplete_and_constant_correlation(self):
        dates=['2024-12-30','2024-12-31','2025-01-02','2025-02-03']
        prices=fixture_frame('BBCA.JK',dates,[100,110,115,121])
        rows=period_performance(prices,'2024-12-30','2025-02-03','Y').set_index('period')
        self.assertAlmostEqual(rows.loc['2025','return_pct'],10)
        self.assertTrue(rows.loc['2025','range_incomplete'])
        constant=fixture_frame('BBCA.JK',pd.bdate_range('2025-01-01',periods=25),[100]*25)
        cell=correlations(constant).iloc[0]
        self.assertEqual(cell.matched_returns,24)
        self.assertIsNone(cell.correlation)

    def test_observation_validation_and_non_destructive_legacy(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/'validation.db';init_db(path)
            row=fixture_frame('BBCA.JK',['2025-01-01'],[100]).iloc[0].to_dict()
            row['date']='2025-01-01'
            for changes in ({'close':float('inf')},{'close':0},{'observed_date':'2024-12-31'},
                            {'fetched_at':None},{'source_symbol':''},{'fx_date':'2025-01-02'}):
                with self.assertRaises(ValueError):save_observations([{**row,**changes}],path)
            save_observations([row],path);save_observations([row],path)
            with get_connection(path) as conn:
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM price_observations').fetchone()[0],1)
                self.assertEqual(conn.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM price_history_legacy').fetchone()[0],0)

    def test_api_validation_refresh_auth_and_rate_limit(self):
        with TemporaryDirectory() as temp, patch('src.dashboard_data.Ingestion.start'):
            with TestClient(create_app(Path(temp)/'api.db',auto_fetch=False)) as client:
                for params in ({'ticker':'USDIDR=X'},{'fee_bps':-1},{'risk_free':'NaN'},
                               {'start':'2025-02-01','end':'2025-01-01'},
                               {'start':'1900-01-01','end':'2025-01-01'}):
                    self.assertEqual(client.get('/api/dashboard',params=params).status_code,422)
                with patch.dict('os.environ',{'INDOINVEST_REFRESH_TOKEN':'synthetic-test-token'}):
                    self.assertEqual(client.post('/api/refresh').status_code,401)
                    headers={'Authorization':'Bearer synthetic-test-token'}
                    self.assertEqual(client.post('/api/refresh',headers=headers).status_code,202)
                    self.assertEqual(client.post('/api/refresh',headers=headers).status_code,429)

    def test_daily_sharpe_by_hand(self):
        values=pd.Series([100,110,99,108.9],index=pd.bdate_range('2025-01-01',periods=4))
        # Observed returns = +10%, -10%, +10%; sample variance = .0133333.
        sd=(.013333333333333334)**.5
        expected=(1/30-((1.06)**(1/252)-1))/sd*(252**.5)
        self.assertAlmostEqual(calculate_metrics(values)['sharpe_ratio'],expected,places=10)

    def test_comparison_carry_and_unknown_legacy_are_excluded(self):
        frame=fixture_frame('BBCA.JK',['2025-01-02','2025-01-03','2025-01-06'],[100,100,110])
        frame.loc[1,'is_observed']=0
        self.assertEqual(len(observed_frame(frame)),2)
        result=calculate_metrics(frame)
        self.assertIsNone(result['volatility_pct'])  # only one genuine return
        legacy=frame.drop(columns=['is_observed','session_verified','session_close_at'])
        legacy['observed_date']=None
        self.assertTrue(observed_frame(legacy).empty)

    def test_no_holiday_execution_and_late_news(self):
        frame=fixture_frame('BBCA.JK',['2025-01-06','2025-01-07','2025-01-09','2025-01-10'],[100,110,120,130])
        news=pd.DataFrame([{'published_at':'2025-01-07T10:00:00Z','fetched_at':'2025-01-07T10:01:00Z','score':1}])
        result=run_backtest(frame,news,sma_period=2,sentiment_window=7,min_news_days=1,fee_bps=0,slippage_bps=0)
        # 10:00 UTC = 17:00 WIB, after Jan 7 cutoff. First eligible signal Jan 9.
        self.assertEqual(result['trades'].execution_date.dt.strftime('%Y-%m-%d').tolist(),['2025-01-10'])
        self.assertEqual(result['trades'].signal_date.tolist(),['2025-01-09'])
        news['fetched_at']='2025-01-11T00:00:00Z'
        self.assertEqual(len(run_backtest(frame,news,sma_period=2,min_news_days=1)['trades']),0)

    def test_unverified_futures_cannot_trade(self):
        frame=fixture_frame('GC=F',['2025-01-06','2025-01-07'],[100,110],verified=0)
        result=run_backtest(frame)
        self.assertTrue(result['curve'].empty)
        self.assertIn('verified',result['methodology']['blocked_reason'])
        unknown=fixture_frame('BBCA.JK',['2025-01-06','2025-01-07'],[100,110]).drop(columns=['session_verified','session_close_at'])
        self.assertTrue(run_backtest(unknown)['baseline_trades'].empty)

    def test_cost_cash_qty_and_no_forced_liquidation_by_hand(self):
        close=pd.Series([100.,100.,100.],index=pd.bdate_range('2025-01-01',periods=3))
        result=run_backtest(close,initial_capital=1000,fee_bps=100,slippage_bps=100)
        trade=result['baseline_trades'].iloc[0]
        # Buy at 101; qty=1000/(101*1.01); fee=qty*101*.01.
        qty=1000/102.01
        self.assertAlmostEqual(trade['qty'],qty)
        self.assertAlmostEqual(trade['fee'],1000/101)
        self.assertAlmostEqual(trade['cash'],0,places=8)
        self.assertAlmostEqual(result['summary']['buy_and_hold']['final_value'],qty*100)
        self.assertEqual(result['summary']['buy_and_hold']['trades'],1)
        self.assertAlmostEqual(result['summary']['buy_and_hold']['net_cost'],1000-qty*100)
        self.assertAlmostEqual(result['summary']['buy_and_hold']['max_drawdown_pct'],(qty*.1-1)*100)

    def test_monthly_gap_and_boundary(self):
        frame=fixture_frame('BBCA.JK',['2025-01-15','2025-01-31','2025-02-28','2025-04-30'],[90,100,110,121])
        result=period_performance(frame,'2025-01-15','2025-04-30').set_index('period')
        self.assertTrue(result.loc['2025-01','range_incomplete'])
        self.assertTrue(pd.isna(result.loc['2025-01','return_pct']))
        self.assertAlmostEqual(result.loc['2025-02','return_pct'],10)
        self.assertEqual(result.loc['2025-03','observations'],0)
        self.assertTrue(pd.isna(result.loc['2025-04','return_pct']))
        current=period_performance(frame,'2025-01-01','2025-12-31',as_of='2025-02-10').set_index('period')
        self.assertTrue(current.loc['2025-02','range_incomplete'])

    def test_matched_benchmark_and_correlations(self):
        dates=pd.bdate_range('2025-01-01',periods=25)
        prices=pd.concat([fixture_frame('BBCA.JK',dates,np.cumprod(np.r_[100,np.tile([1.02,.99],12)])),
                          fixture_frame('^JKSE',dates,np.cumprod(np.r_[100,np.tile([1.01,.995],12)]))])
        result=benchmark_comparison(prices).set_index('ticker').loc['BBCA.JK']
        expected=((1.02*.99)**12-(1.01*.995)**12)*100
        self.assertAlmostEqual(result.relative_return_pp,expected)
        corr=correlations(prices)
        pair=corr[(corr.asset_a=='BBCA.JK')&(corr.asset_b=='^JKSE')].iloc[0]
        self.assertEqual(pair.matched_returns,24)
        self.assertAlmostEqual(pair.correlation,1)

    def test_drawdown_episode(self):
        prices=fixture_frame('BBCA.JK',pd.bdate_range('2025-01-01',periods=4),[100,120,90,120])
        timeline,episodes=drawdowns(prices)
        self.assertAlmostEqual(timeline.drawdown_pct.min(),-25)
        self.assertEqual(episodes.iloc[0].recovery_date,'2025-01-06')

    def test_csv_injection_and_empty_headers(self):
        text=csv_text(pd.DataFrame({'title':['=HYPERLINK("evil")','  +1','@SUM(A1)','safe'],'return_pct':[-10,0,None,1]}),'demo','2025-01-01','2025-12-31')
        self.assertIn("'=HYPERLINK",text);self.assertIn("'  +1",text);self.assertIn('SYNTHETIC' if 'SYNTHETIC' in text else 'demo',text)
        self.assertIn('source_mode',csv_text(pd.DataFrame(columns=['ticker']),'demo','a','b'))

    def test_sql_matches_python_without_price_news_multiplication(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/'sql.db';init_db(path)
            prices=pd.concat([fixture_frame('BBCA.JK',['2025-01-31','2025-02-28'],[100,110]),
                              fixture_frame('^JKSE',['2025-01-31','2025-02-28'],[100,105])])
            rows=prices.to_dict('records')
            for row in rows:row['date']=row['date'].date().isoformat()
            save_observations(rows,path)
            save_news([{'ticker':'BBCA.JK','title':'Synthetic fixture '+str(i),'url':'https://example.invalid/'+str(i),
                        'description':'synthetic','published_at':'2025-02-28T00:00:00Z','fetched_at':'2025-02-28T00:00:00Z',
                        'source':'fixture','score':0,'label':'Netral'} for i in range(3)],path)
            sql=run_sql(path,'2025-01-01','2025-02-28','2025-03-01')
            monthly=sql['02_monthly_performance'];bank=monthly[(monthly.ticker=='BBCA.JK')&(monthly.period=='2025-02')].iloc[0]
            self.assertAlmostEqual(bank.return_pct,10)
            relative=sql['05_benchmark_analysis'].iloc[0]
            self.assertAlmostEqual(relative.relative_return_pp,5)
            comparison=sql['03_asset_comparison'].set_index('ticker')
            self.assertEqual(comparison.loc['BBCA.JK','observations'],2)
            self.assertAlmostEqual(comparison.loc['BBCA.JK','total_return_pct'],calculate_metrics(prices[prices.ticker=='BBCA.JK'])['total_return_pct'])
            sentiment=sql['04_sentiment_summary'].set_index('ticker')
            self.assertEqual(sentiment.loc['BBCA.JK','neutral'],3)
            self.assertEqual(sentiment.loc['BBRI.JK','coverage'],'no_news')
            self.assertTrue(pd.isna(sentiment.loc['BBRI.JK','mean_score']))

    def test_lexicon_regressions_are_not_evaluation_claims(self):
        examples={'tidak mengalami kenaikan laba':'Negatif','rugi mengecil, kinerja membaik':'Positif',
                  'laba tumbuh tetapi rugi membengkak':'Negatif','saham tidak naik':'Negatif',
                  'suku bunga naik':'Netral','laba sangat meningkat':'Positif'}
        for text,label in examples.items():
            result=analyze_sentiment(text);self.assertEqual(result['label'],label,text)
            self.assertEqual(result['model_version'],MODEL_VERSION)

    def test_evaluation_arithmetic_and_empty_dataset_blocker(self):
        result=classification_report(['Positif','Netral','Negatif'],['Positif','Negatif','Negatif'])
        self.assertAlmostEqual(result['accuracy'],2/3)
        self.assertEqual(result['confusion_matrix_true_rows_predicted_columns'],[[1,0,0],[0,0,1],[0,0,1]])
        template=pd.read_csv('data/evaluation/template.csv')
        with self.assertRaisesRegex(ValueError,'empty'):grouped_split(template)

    def test_demo_reproducible_and_api_exports_are_explicit(self):
        a,_=demo_data();b,_=demo_data();pd.testing.assert_frame_equal(a,b)
        with TemporaryDirectory() as temp:
            with patch('src.quotes.requests.get',side_effect=AssertionError('network forbidden')):
                with TestClient(create_app(Path(temp)/'demo.db',demo_only=True)) as client:
                    d=client.get('/api/dashboard',params={'start':'2025-01-01','end':'2025-12-31'}).json()
                    self.assertTrue(d['demo'])
                    self.assertEqual(len(d['correlation']),25)
                    exported=client.get('/api/export/metrics',params={'start':'2025-01-01','end':'2025-12-31'})
                    self.assertIn('SYNTHETIC_DEMO_SEED_42',exported.text)
                    self.assertEqual(client.post('/api/refresh').status_code,403)
                    self.assertTrue(client.get('/api/quotes').json()['demo'])
                    import io,json
                    parsed=pd.read_csv(io.StringIO(exported.text))
                    expected={r['ticker']:r['total_return_pct'] for r in d['metrics']}
                    self.assertEqual(set(parsed.ticker),set(expected))
                    for row in parsed.itertuples():self.assertAlmostEqual(row.total_return_pct,expected[row.ticker])
                    # Strict JSON parser rejects nonstandard NaN/Infinity constants.
                    json.loads(client.get('/api/dashboard',params={'mode':'demo','start':'2000-01-01','end':'2000-01-02'}).text,
                               parse_constant=lambda value: self.fail('Invalid JSON constant '+value))


if __name__=='__main__':unittest.main()
