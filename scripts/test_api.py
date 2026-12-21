"""Offline integration tests for the Python web API."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import create_app
from src.database import save_prices


class WebAPITests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.db = Path(self.temp.name) / 'test.db'
        self.context = TestClient(create_app(self.db, auto_fetch=False))
        self.client = self.context.__enter__()

    def tearDown(self):
        self.context.__exit__(None, None, None)
        self.temp.cleanup()

    def test_empty_database_demo_and_all_assets(self):
        response = self.client.get('/api/dashboard')
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertTrue(result['demo'])
        self.assertEqual(len(result['metrics']), 5)
        self.assertGreater(len(result['normalized']), 700)
        self.assertIn('strategy', result['summary'])
        self.assertEqual(self.client.get('/api/health').json(), {'status': 'ok'})
        self.assertNotIn('NaN', response.text)
        self.assertNotIn('Infinity', response.text)

    def test_market_cache_and_missing_data(self):
        save_prices([{'ticker': 'GC=F', 'date': '2026-01-01', 'close': 30_000_000, 'currency': 'IDR'},
                     {'ticker': 'GC=F', 'date': '2026-01-02', 'close': 30_300_000, 'currency': 'IDR'}], self.db)
        result = self.client.get('/api/dashboard', params={'ticker': 'GC=F', 'start': '2026-01-01', 'end': '2026-01-02'}).json()
        self.assertFalse(result['demo'])
        self.assertEqual(result['sources'][0]['ticker'], 'GC=F')
        self.assertIn('source_url', result['sources'][0])
        self.assertEqual(len(result['metrics']), 1)
        self.assertAlmostEqual(result['metrics'][0]['total_return_pct'], 1)
        self.assertIsNone(result['metrics'][0]['sharpe_ratio'])
        self.assertEqual(result['news'], [])
        self.assertEqual(result['summary']['strategy']['trades'], 0)
        result = self.client.get('/api/dashboard', params={'start':'2000-01-01','end':'2000-01-02'}).json()
        self.assertFalse(result['demo'])
        self.assertEqual(result['metrics'], [])
        self.assertEqual(result['curve'], [])

    def test_parameters_and_strategy(self):
        for params in ({'start':'2026-05-01','end':'2026-01-01'}, {'ticker':'INVALID'},
                       {'sma':0}, {'risk_free':'nan'}, {'window':0}, {'threshold':2}, {'mode':'invalid'}):
            self.assertEqual(self.client.get('/api/dashboard',params=params).status_code,422,params)
        result = self.client.get('/api/dashboard',params={'mode':'demo','ticker':'GC=F','sma':2,'window':1,'threshold':0}).json()
        self.assertEqual(result['ticker'],'GC=F')
        self.assertTrue(result['demo'])
        self.assertGreater(len(result['trades']),0)

    def test_refresh_is_explicit(self):
        with patch('src.dashboard_data.Ingestion.start') as start:
            self.assertEqual(self.client.post('/api/refresh').status_code,202)
            start.assert_called_once()


if __name__ == '__main__':
    unittest.main()
