"""Provider parsing, provenance, cache, and SQLite migration regression tests."""
from pathlib import Path
from contextlib import closing
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import pandas as pd

from src.alternative_data import archive_file, archive_prices, frankfurter_prices
from src.database import get_connection, init_db, save_prices
from src.market_data import download_prices


class AlternativeTests(unittest.TestCase):
    def setUp(self):
        self.start, self.end = pd.Timestamp('2026-01-01'), pd.Timestamp('2026-01-03')

    def test_stock_adjusted_close_and_exclusive_end(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'stocks.csv'
            path.write_text('date,ticker,close,adj_close\n2026-01-01,BBCA,100,90\n2026-01-02,BBCA,110,99\n2026-01-03,BBCA,120,108\n2026-01-01,BBRI,200,180\n')
            with patch('src.alternative_data.archive_file', return_value=path):
                frame = archive_prices('BBCA.JK', self.start, self.end)
            self.assertEqual(frame.Close.tolist(), [90, 99])
            self.assertEqual(frame.attrs['source_symbol'], 'BBCA')
            self.assertEqual(frame.attrs['price_basis'], 'adjusted_close')

    def test_archive_download_is_cached_and_html_rejected(self):
        response = Mock()
        response.iter_content.return_value = [b'date,symbol,close\n2026-01-01,GC=F,2000\n']
        with TemporaryDirectory() as temp, patch('src.alternative_data.requests.get') as get:
            get.return_value.__enter__.return_value = response
            first = archive_file('commodity-prices', temp)
            second = archive_file('commodity-prices', temp)
            self.assertEqual(first, second)
            get.assert_called_once()
        response.iter_content.return_value = [b'<html>Not market data</html>']
        with TemporaryDirectory() as temp, patch('src.alternative_data.requests.get') as get:
            get.return_value.__enter__.return_value = response
            with self.assertRaises(ValueError):
                archive_file('commodity-prices', temp)
            self.assertFalse((Path(temp) / 'commodity-prices.csv').exists())
            self.assertEqual(list(Path(temp).glob('*.tmp')), [])

    def test_fx_base_validation_and_observation_dates(self):
        response = Mock()
        response.json.return_value = {'base':'USD','amount':1,'rates':{
            '2025-12-31':{'IDR':15000},'2026-01-01':{'IDR':15100},'2026-01-02':{'IDR':15200}}}
        with patch('src.alternative_data.requests.get',return_value=response):
            frame = frankfurter_prices(self.start, self.end)
            self.assertEqual(frame.Close.tolist(),[15100,15200])
            self.assertEqual(frame.attrs['price_basis'],'reference_fx_rate')
            response.json.return_value = {'base':'IDR','amount':1,'rates':{}}
            with self.assertRaises(ValueError):
                frankfurter_prices(self.start,self.end)

    def test_alternatives_precede_direct_yahoo(self):
        frame = pd.DataFrame({'Close':[100]},index=[self.start])
        with patch('src.market_data.alternative_prices',return_value=frame), \
             patch('src.market_data.yahoo_prices') as yahoo:
            self.assertIs(download_prices('BBCA.JK',self.start,self.end),frame)
            yahoo.assert_not_called()
        with patch('src.market_data.alternative_prices',side_effect=ValueError('bad archive')), \
             patch('src.market_data.yahoo_prices',return_value=frame) as yahoo:
            result = download_prices('BBCA.JK',self.start,self.end)
            self.assertEqual(result.attrs['source'],'Yahoo Finance')
            yahoo.assert_called_once()

    def test_existing_database_migration_preserves_rows(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/'legacy.db'
            with closing(sqlite3.connect(path)) as conn:
                with conn:
                    conn.execute('CREATE TABLE price_history (ticker TEXT, date TEXT, close REAL, currency TEXT, PRIMARY KEY(ticker,date))')
                    conn.execute("INSERT INTO price_history VALUES ('BBCA.JK','2026-01-01',9000,'IDR')")
            init_db(path)
            init_db(path)
            with get_connection(path) as conn:
                row=dict(conn.execute('SELECT * FROM price_history').fetchone())
                self.assertEqual(row['close'],9000)
                self.assertEqual(row['source'],'Yahoo Finance (cache lama)')
            row.update(source='Aethereal (mirror Yahoo Finance)',source_symbol='BBCA',unit='IDR/share',
                       observed_date='2026-01-01')
            save_prices([row],path)
            with get_connection(path) as conn:
                self.assertEqual(conn.execute('SELECT source_symbol FROM price_history').fetchone()[0],'BBCA')


if __name__ == '__main__':
    unittest.main()
