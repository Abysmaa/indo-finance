"""Offline transport tests: deadlines, host failover, proxy hygiene, cache recovery."""
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import pandas as pd
from curl_cffi import requests
from fastapi.testclient import TestClient

from app import create_app
from src.data_fetcher import fetch_prices
from src.database import get_connection, save_prices
from src.yahoo_client import download_prices, parse_chart, yfinance_download


def payload(symbol='BBCA.JK'):
    return {'chart': {'error': None, 'result': [{
        'meta': {'symbol': symbol, 'exchangeTimezoneName': 'Asia/Jakarta'},
        'timestamp': [1767229200, 1767315600],
        'indicators': {'quote': [{'close': [100, 110]}], 'adjclose': [{'adjclose': [90, 99]}]}}]}}


class YahooTests(unittest.TestCase):
    def setUp(self):
        self.start, self.end = pd.Timestamp('2026-01-01'), pd.Timestamp('2026-01-06')

    def test_adjusted_close_and_symbol_check(self):
        result = parse_chart(payload(), 'BBCA.JK')
        self.assertEqual(result.Close.tolist(), [90, 99])
        with self.assertRaises(ValueError):
            parse_chart(payload('WRONG'), 'BBCA.JK')
        empty = payload()
        empty['chart']['result'][0]['indicators']['adjclose'][0]['adjclose'] = [None, None]
        with self.assertRaises(ValueError):
            parse_chart(empty, 'BBCA.JK')

    def test_yfinance_deadline(self):
        with patch('src.yahoo_client.subprocess.run', side_effect=subprocess.TimeoutExpired('python',20)) as run:
            with self.assertRaises(TimeoutError):
                yfinance_download('BBCA.JK', self.start, self.end)
            self.assertEqual(run.call_args.kwargs['timeout'],20)

    def test_host_failover(self):
        success = Mock(status_code=200)
        success.json.return_value = payload()
        session = Mock()
        session.get.side_effect = [requests.exceptions.Timeout('timeout'),success]
        with patch('src.yahoo_client.yfinance_download',side_effect=TimeoutError), \
             patch('src.yahoo_client.yahoo_requests.Session') as factory:
            factory.return_value.__enter__.return_value = session
            result = download_prices('BBCA.JK',self.start,self.end)
        self.assertEqual(result.Close.tolist(),[90,99])
        self.assertIn('query1.',session.get.call_args_list[0].args[0])
        self.assertIn('query2.',session.get.call_args_list[1].args[0])

    def test_retry_bounded_and_proxy_credentials_not_exposed(self):
        session=Mock()
        session.get.side_effect=requests.exceptions.Timeout('secret-user:secret-password')
        with patch.dict('os.environ',{'YAHOO_PROXY':'http://secret-user:secret-password@localhost:9999'}), \
             patch('src.yahoo_client.yfinance_download',side_effect=TimeoutError), \
             patch('src.yahoo_client.time.sleep'), \
             patch('src.yahoo_client.yahoo_requests.Session') as factory:
            factory.return_value.__enter__.return_value=session
            with self.assertRaises(ConnectionError) as error:
                download_prices('BBCA.JK',self.start,self.end)
        self.assertEqual(session.get.call_count,4)
        self.assertNotIn('secret',str(error.exception))

    def test_rate_limit_stops_immediately(self):
        session=Mock()
        session.get.return_value.status_code=429
        with patch('src.yahoo_client.yfinance_download',side_effect=TimeoutError), \
             patch('src.yahoo_client.yahoo_requests.Session') as factory:
            factory.return_value.__enter__.return_value=session
            with self.assertRaisesRegex(RuntimeError,'429'):
                download_prices('BBCA.JK',self.start,self.end)
        self.assertEqual(session.get.call_count,1)

    def test_failure_preserves_cache_and_startup_recovers_partial_cache(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/'cache.db'
            save_prices([{'ticker':'BBCA.JK','date':'2026-01-01','close':9000,'currency':'IDR'}],path)
            with patch('src.data_fetcher.download_prices',side_effect=ConnectionError('offline')):
                result=fetch_prices(self.start,self.end,path)
            self.assertEqual(len(result['errors']),6)
            with get_connection(path) as conn:
                self.assertEqual(conn.execute('SELECT close FROM price_history').fetchone()[0],9000)
            with patch('app.Ingestion') as factory:
                service=factory.return_value
                with TestClient(create_app(path)):
                    service.start.assert_called_once_with(prices=True,news=True)


if __name__ == '__main__':
    unittest.main()
