from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from src.database import init_db
from src.quotes import parse_quote, QuoteService


class QuoteTests(unittest.TestCase):
    def test_market_timestamp_not_download_timestamp(self):
        checked = datetime(2026,12,21,tzinfo=timezone.utc)
        payload = {'security':{'code':'BBCA'},'summary':{'price':5975,'lastTime':1797585295,'lastDate':'1970-01-21'}}
        quote = parse_quote(payload,'BBCA.JK',checked)
        self.assertTrue(quote['as_of'].startswith('2026-12-18'))
        self.assertNotEqual(quote['as_of'],quote['fetched_at'])
        self.assertEqual(quote['status'],'delay_unverified')
        payload['summary']['price'] = float('inf')
        with self.assertRaises(ValueError):
            parse_quote(payload,'BBCA.JK',checked)

    def test_unavailable_quotes_cached_without_fake_market_time(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/'test.db'
            init_db(path)
            service = QuoteService(path)
            with patch('src.quotes.requests.get',side_effect=TimeoutError) as get:
                result = service.snapshot()
                self.assertIs(service.snapshot(),result)
                self.assertEqual(get.call_count,4)
            self.assertFalse(result['realtime_verified'])
            self.assertIsNone(result['quotes'][0]['price'])
            self.assertIsNone(result['quotes'][0]['as_of'])


if __name__=='__main__':
    unittest.main()
