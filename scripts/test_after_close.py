"""Post-close scheduling and session boundaries using synthetic provider rows."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import pandas as pd
from src.dashboard_data import price_refresh_due
from src.data_fetcher import fetch_prices
from src.database import get_connection


class AfterCloseTests(unittest.TestCase):
    def test_same_day_idx_only_after_cutoff_and_no_gold_fx_today(self):
        def download(ticker,start,end):
            return pd.DataFrame({'Close':[100.,101.]},index=pd.to_datetime(['2026-12-18','2026-12-21']))
        with TemporaryDirectory() as temp, patch('src.data_fetcher.download_prices',side_effect=download):
            for now,expected in [('2026-12-21T16:29:00+07:00','2026-12-18'),('2026-12-21T16:30:00+07:00','2026-12-21')]:
                path=Path(temp)/(now[11:16].replace(':','')+'.db')
                fetch_prices(start='2026-12-18',db_path=path,now=now)
                with get_connection(path) as conn:
                    self.assertEqual(conn.execute("SELECT MAX(date) FROM price_observations WHERE ticker='BBCA.JK'").fetchone()[0],expected)
                    self.assertEqual(conn.execute("SELECT MAX(date) FROM price_observations WHERE ticker='GC=F'").fetchone()[0],'2026-12-18')

    def test_bounded_retry_and_weekend(self):
        prices=pd.DataFrame([{'ticker':t,'date':pd.Timestamp('2026-12-18'),'fetched_at':'2026-12-21T09:00:00Z'} for t in ('BBCA.JK','BBRI.JK','BMRI.JK','^JKSE','GC=F')])
        self.assertFalse(price_refresh_due(prices,{},'2026-12-21T09:20:00Z'))
        self.assertTrue(price_refresh_due(prices,{},'2026-12-21T09:30:00Z'))
        status={'Harga':{'started_at':'2026-12-21T09:31:00Z'}}
        self.assertFalse(price_refresh_due(prices,status,'2026-12-21T09:45:00Z'))
        self.assertTrue(price_refresh_due(prices,status,'2026-12-21T10:01:00Z'))
        prices['fetched_at']='2026-12-20T09:00:00Z'
        self.assertFalse(price_refresh_due(prices,{},'2026-12-20T10:00:00Z'))


if __name__ == '__main__': unittest.main()
