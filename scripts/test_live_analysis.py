from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import pandas as pd

from fastapi.testclient import TestClient
from app import create_app
from src.dashboard_data import Ingestion, load_data
from src.live_analysis import analyze_assets


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.path = Path(self.temp.name) / 'test.db'
        self.prices, self.news = load_data(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_all_assets_empty_data_not_neutral_or_synthetic(self):
        result = analyze_assets(self.prices, self.news, {'quotes': []})
        self.assertEqual(len(result['assets']), 5)
        self.assertFalse(result['realtime_verified'])
        for asset in result['assets']:
            self.assertIsNone(asset['sentiment_24h'])
            self.assertIsNone(asset['sma20'])
            self.assertIsNone(asset['quote'])
            self.assertEqual(asset['news_count_24h'], 0)

    def test_news_excludes_future_old_and_invalid_scores(self):
        now = pd.Timestamp('2026-12-21T12:00:00Z')
        news = pd.DataFrame([
            {'ticker':'BBCA.JK','published_at':now-pd.Timedelta(hours=1),'score':1,'title':'Laba naik','url':'https://example.com/news','source':'Test'},
            {'ticker':'BBCA.JK','published_at':now+pd.Timedelta(hours=1),'score':-1,'title':'Future','url':None,'source':'Test'},
            {'ticker':'BBCA.JK','published_at':now-pd.Timedelta(hours=30),'score':-1,'title':'Old','url':None,'source':'Test'},
            {'ticker':'BBCA.JK','published_at':now,'score':99,'title':'Bad','url':None,'source':'Test'},
        ])
        prices = pd.DataFrame({'ticker':['BBCA.JK']*20,'date':pd.date_range('2026-11-01',periods=20),'close':range(100,120)})
        result=analyze_assets(prices, news, {'quotes':[{'ticker':'BBCA.JK','price':1}]}, now)
        asset=result['assets'][0]
        self.assertEqual(asset['news_count_24h'],1)
        self.assertEqual(asset['sentiment_24h'],1)
        self.assertEqual(asset['trend'],'Di atas SMA20')
        self.assertEqual(asset['daily_close'],119)
        self.assertEqual(asset['sma20'],109.5)
        self.assertEqual(asset['quote']['price'],1)  # Doesn't enter daily SMA.

    def test_api_analysis_has_five_assets_without_network_dependency(self):
        with TestClient(create_app(self.path, auto_fetch=False)) as client:
            with patch('app.QuoteService.snapshot',return_value={'quotes':[],'checked_at':'2026-12-21T00:00:00Z'}):
                response=client.get('/api/analysis')
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(len(response.json()['assets']),5)
            self.assertNotIn('NaN',response.text)

    def test_news_job_reports_actual_check_time(self):
        service=Ingestion(self.path)
        try:
            result=service._run(lambda **kwargs:{'saved':{},'errors':{}})
            self.assertIn('started_at',result)
            self.assertIn('finished_at',result)
        finally:
            service.executor.shutdown()


if __name__=='__main__':
    unittest.main()
