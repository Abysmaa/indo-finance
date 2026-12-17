"""Offline Streamlit integration tests: python -m unittest scripts.test_dashboard -v."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

from src.dashboard_data import Ingestion, demo_data, load_data
from src.database import save_prices

APP = Path(__file__).resolve().parents[1] / 'app.py'


class DashboardTests(unittest.TestCase):
    def setUp(self):
        st.cache_resource.clear()

    def run_app(self, data):
        service = Mock()
        service.status.return_value = {}
        return (patch('src.dashboard_data.Ingestion', return_value=service),
                patch('src.dashboard_data.load_data', return_value=data))

    def test_populated_dashboard_and_controls(self):
        data = demo_data()
        a, b = self.run_app(data)
        with a, b:
            app = AppTest.from_file(str(APP)).run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(len(app.tabs), 4)
            self.assertEqual(len(app.get('plotly_chart')), 5)
            self.assertEqual(app.metric[0].value, '5')
            app.selectbox[0].select('GC=F').run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(app.metric[2].value, 'GC=F')
            app.slider[0].set_value(8.0).run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            # A future/no-price interval must leave all tabs usable.
            day = pd.Timestamp.today().normalize() - pd.Timedelta(days=2000)
            app.date_input[0].set_value((day.date(), (day + pd.Timedelta(days=1)).date())).run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(app.metric[0].value, '0')

    def test_fresh_database_fallback(self):
        with TemporaryDirectory() as temp:
            data = load_data(Path(temp) / 'fresh.db')
            a, b = self.run_app(data)
            with a, b:
                app = AppTest.from_file(str(APP)).run(timeout=30)
                self.assertEqual(len(app.exception), 0)
                self.assertEqual(len(app.tabs), 4)
                self.assertTrue(any('MODE DEMO' in warning.value for warning in app.warning))
                self.assertEqual(app.metric[0].value, '5')

    def test_missing_news_and_partial_prices(self):
        prices, news = demo_data()
        prices = prices[prices['ticker'] == 'BBCA.JK']
        a, b = self.run_app((prices, news.iloc[:0]))
        with a, b:
            app = AppTest.from_file(str(APP)).run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            app.selectbox[0].select('GC=F').run(timeout=30)
            self.assertEqual(len(app.exception), 0)

    def test_background_ingestion_persists_prices_and_reports_errors(self):
        def price_job(db_path):
            count = save_prices([{'ticker': 'BBCA.JK', 'date': '2026-01-01',
                                  'close': 9000, 'currency': 'IDR'}], db_path)
            return {'saved': {'BBCA.JK': count}, 'errors': {}}

        with TemporaryDirectory() as temp:
            service = Ingestion(Path(temp) / 'data.db')
            try:
                with patch('src.dashboard_data.fetch_prices', side_effect=price_job), \
                     patch('src.dashboard_data.fetch_news', side_effect=TimeoutError('offline')):
                    service.start()
                    service.jobs['Harga'].result(timeout=5)
                    with self.assertRaises(TimeoutError):
                        service.jobs['Berita'].result(timeout=5)
                self.assertFalse(service.status()['Harga']['running'])
                self.assertIn('offline', service.status()['Berita']['errors']['proses'])
                prices, _ = load_data(service.db_path)
                self.assertEqual(len(prices), 1)
            finally:
                service.executor.shutdown(wait=True)


if __name__ == '__main__':
    unittest.main()
