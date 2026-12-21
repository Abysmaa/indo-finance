"""Offline regression checks: python -m unittest scripts.test_analytics -v."""
import unittest

import numpy as np
import pandas as pd

from src.metrics import calculate_metrics
from src.backtester import run_backtest


def prices(values):
    return pd.Series(values, index=pd.date_range('2024-01-01', periods=len(values)))


class MetricsTests(unittest.TestCase):
    def test_formulas(self):
        close = pd.Series([100., 120., 90., 110.],
                          index=pd.to_datetime(['2023-01-01', '2023-05-01', '2023-09-01', '2024-01-01']))
        result = calculate_metrics(close)
        cagr = 1.1 ** (365.25 / 365) - 1
        vol = np.std([.2, -.25, 110 / 90 - 1], ddof=1) * np.sqrt(252)
        self.assertAlmostEqual(result['total_return_pct'], 10)
        self.assertAlmostEqual(result['cagr_pct'], cagr * 100)
        self.assertAlmostEqual(result['volatility_pct'], vol * 100)
        self.assertAlmostEqual(result['sharpe_ratio'], (np.mean([.2,-.25,110/90-1])-((1.06)**(1/252)-1))/np.std([.2,-.25,110/90-1],ddof=1)*np.sqrt(252))
        self.assertAlmostEqual(result['max_drawdown_pct'], -25)

    def test_empty_single_flat_invalid(self):
        self.assertTrue(all(v is None for v in calculate_metrics(None).values()))
        self.assertTrue(all(v is None for v in calculate_metrics(prices([0, -1, np.inf, np.nan])).values()))
        single = calculate_metrics(prices([100]))
        self.assertEqual(single['total_return_pct'], 0)
        self.assertIsNone(single['cagr_pct'])
        self.assertIsNone(single['volatility_pct'])
        flat = calculate_metrics(prices([100] * 4))
        self.assertEqual(flat['volatility_pct'], 0)
        self.assertIsNone(flat['sharpe_ratio'])

    def test_extreme_prices_never_return_nan_or_inf(self):
        for values in ([1e-300, 1e300, 1e-300], [1e-300, 1e300], [1e300, 1e-300], [100, 100]):
            result = calculate_metrics(prices(values))
            self.assertTrue(all(v is None or np.isfinite(v) for v in result.values()), result)

    def test_missing_day_is_excluded_from_risk_statistics(self):
        missing = calculate_metrics(prices([100, np.nan, 110, 110]))
        filled = calculate_metrics(prices([100, 100, 110, 110]))
        self.assertNotEqual(missing['volatility_pct'], filled['volatility_pct'])
        self.assertAlmostEqual(missing['volatility_pct'],np.std([.1,0],ddof=1)*np.sqrt(252)*100)


class BacktestTests(unittest.TestCase):
    def test_execution_and_ledger(self):
        close = prices([100., 110., 120., 90., 80.])
        news = prices([1., 1., 1., -1., -1.])
        result = run_backtest(close, news, initial_capital=1000, sma_period=2, sentiment_window=1,fee_bps=0,slippage_bps=0,min_news_days=1)
        # Day 2 buy signal executes day 3 at 120. Day 4 sell executes day 5 at 80.
        self.assertEqual(result['trades']['action'].tolist(), ['BUY', 'SELL'])
        self.assertEqual(result['trades']['date'].tolist(), [close.index[2], close.index[4]])
        np.testing.assert_allclose(result['curve']['strategy'], [1000, 1000, 1000, 750, 1000 * 80 / 120])
        self.assertEqual(result['summary']['strategy']['trades'], 2)
        self.assertAlmostEqual(result['summary']['buy_and_hold']['total_return_pct'], -20)

    def test_empty_no_news_warmup(self):
        result = run_backtest(None)
        self.assertTrue(result['curve'].empty)
        self.assertEqual(result['summary']['strategy']['final_value'], 10_000_000)
        self.assertEqual(result['summary']['buy_and_hold']['trades'], 0)
        for news in (None, prices([1., 1., 1.])):
            result = run_backtest(prices([100, 110, 120]), news)
            self.assertEqual(result['summary']['strategy']['trades'], 0)
            self.assertEqual(result['summary']['strategy']['total_return_pct'], 0)

    def test_future_news_does_not_change_past(self):
        close = prices([100., 110., 120., 130., 140.])
        first = prices([1., 1., 1., 1., 1.])
        second = first.copy()
        second.iloc[-1] = -1
        a = run_backtest(close, first, sma_period=2, sentiment_window=1,fee_bps=0,slippage_bps=0,min_news_days=1)
        b = run_backtest(close, second, sma_period=2, sentiment_window=1,fee_bps=0,slippage_bps=0,min_news_days=1)
        pd.testing.assert_series_equal(a['curve']['strategy'], b['curve']['strategy'])

    def test_news_dates_and_rolling(self):
        close = pd.Series([100., 110.], index=pd.to_datetime(['2024-01-08', '2024-01-09']))
        news = pd.DataFrame({'published_at': ['2024-01-07T02:00:00Z', '2024-01-07T03:00:00Z', None],
                             'score': [1., 0., -1.]})
        result = run_backtest(close, news, sentiment_window=2)
        self.assertEqual(result['curve']['sentiment'].iloc[0],.5)
        self.assertTrue(np.isnan(result['curve']['sentiment'].iloc[1]))

    def test_validation(self):
        for kwargs in ({'initial_capital': 0}, {'sma_period': 0}, {'sentiment_window': -1},
                       {'buy_threshold': np.nan}, {'sell_threshold': .5}):
            with self.assertRaises(ValueError):
                run_backtest(prices([100]), **kwargs)

    def test_gaps_do_not_produce_portfolio_spikes(self):
        result = run_backtest(prices([np.nan, 100, np.nan, 110, 110]), sma_period=2,fee_bps=0,slippage_bps=0)
        np.testing.assert_allclose(result['curve']['buy_and_hold'], [10_000_000, 11_000_000, 11_000_000])
        self.assertTrue(np.isfinite(result['curve'][['strategy', 'buy_and_hold']]).all().all())
        with self.assertRaises(ValueError):
            run_backtest(prices([1e-300, 1e300]))


if __name__ == '__main__':
    unittest.main()
