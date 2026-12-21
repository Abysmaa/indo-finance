"""Offline price conversion and mixed holiday calendar regression tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.data_fetcher import fetch_prices
from src.database import get_connection


class PriceTests(unittest.TestCase):
    def test_holidays_fill_legs_before_gold_conversion(self):
        def download(ticker, *args):
            if ticker == 'GC=F':
                days, values = ['2026-01-02', '2026-01-05'], [2000., 2020.]
            elif ticker == 'USDIDR=X':
                days, values = ['2026-01-01', '2026-01-02', '2026-01-03', '2026-01-05'], [15000., 15100., 15200., 15200.]
            else:
                days, values = ['2026-01-01', '2026-01-05'], [100., 101.]
            return pd.DataFrame({'Close': values}, index=pd.to_datetime(days))

        with TemporaryDirectory() as temp, patch('src.data_fetcher.download_prices', side_effect=download):
            path = Path(temp) / 'prices.db'
            result = fetch_prices('2026-01-01', '2026-01-06', path)
            self.assertFalse(result['errors'])
            self.assertEqual(result['units']['GC=F'], 'IDR/troy ounce')
            with get_connection(path) as conn:
                gold = pd.read_sql_query("SELECT * FROM price_history WHERE ticker='GC=F' ORDER BY date", conn)
                stock = pd.read_sql_query("SELECT * FROM price_history WHERE ticker='BBCA.JK' ORDER BY date", conn)
                native = pd.read_sql_query("SELECT * FROM price_observations WHERE ticker='GC=F' ORDER BY date",conn)
            self.assertEqual(native.date.tolist(),['2026-01-02','2026-01-05'])
            self.assertEqual(native.observed_date.tolist(),native.date.tolist())
            self.assertEqual(native.fx_date.tolist(),native.date.tolist())
            self.assertEqual(native.session_verified.tolist(),[0,0])
            # No gold backfilled before its first observation; no conversion to grams.
            self.assertEqual(gold['date'].tolist(), ['2026-01-02', '2026-01-03', '2026-01-05'])
            np.testing.assert_allclose(gold['close'], [2000 * 15100, 2000 * 15200, 2020 * 15200])
            np.testing.assert_allclose(stock['close'], [100, 100, 100, 101])
            np.testing.assert_allclose(stock['close'].pct_change().dropna(), [0, 0, .01])
            self.assertEqual(stock['observed_date'].tolist(), ['2026-01-01','2026-01-01','2026-01-01','2026-01-05'])
            self.assertTrue(all(gold['unit'] == 'IDR/troy ounce'))

    def test_no_usd_gold_saved_as_idr_when_fx_fails(self):
        def download(ticker, *args):
            if ticker == 'USDIDR=X':
                return pd.DataFrame()
            return pd.DataFrame({'Close': [2000.]}, index=pd.to_datetime(['2026-01-01']))
        with TemporaryDirectory() as temp, patch('src.data_fetcher.download_prices', side_effect=download):
            path = Path(temp) / 'prices.db'
            result = fetch_prices('2026-01-01', '2026-01-06', path)
            self.assertIn('GC=F', result['errors'])
            with get_connection(path) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM price_history WHERE ticker='GC=F'").fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
