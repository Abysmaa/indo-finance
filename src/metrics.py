"""Risk/return metrics for one dated adjusted-close series.

Percentage outputs use percentage points (6 means 6%); risk_free_rate is a
decimal (0.06). Undefined/unrepresentable metrics are None, never NaN/inf.
"""
import numpy as np
import pandas as pd
from .observations import observed_frame


def prepare_prices(prices):
    """Use genuine positive observations only; never fill analytics input.

    Accept a Series with DatetimeIndex or a DataFrame with date/close columns.
    Missing/invalid rows are dropped. Comparison carries are excluded. A frame must contain only one instrument.
    """
    if prices is None or len(prices) == 0:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]), name='close')
    if isinstance(prices, pd.DataFrame):
        if 'ticker' in prices and prices['ticker'].nunique() > 1:
            raise ValueError('Pilih satu ticker sebelum menghitung metrik/backtest')
        if 'date' in prices:
            prices = observed_frame(prices)
        prices = prices.set_index('date')['close'] if 'date' in prices else prices['close']
    if not isinstance(prices, pd.Series):
        raise ValueError('Harga harus berupa Series bertanggal atau DataFrame date/close')
    if not isinstance(prices.index, pd.DatetimeIndex):
        if pd.api.types.is_numeric_dtype(prices.index.dtype):
            raise ValueError('Index harga harus berupa tanggal')
        prices = prices.copy()
        prices.index = pd.to_datetime(prices.index, errors='coerce')
    values = pd.to_numeric(prices, errors='coerce').astype(float)
    if values.index.tz is not None:
        values.index = values.index.tz_convert('Asia/Jakarta').tz_localize(None)
    values.index = values.index.normalize()
    values = values[~values.index.isna()]
    values = values[~values.index.duplicated(keep='last')].sort_index()
    return values.where(np.isfinite(values) & (values > 0)).dropna().rename('close')


def calculate_metrics(prices, risk_free_rate=0.06, trading_days=252):
    """Total return, calendar CAGR, sample volatility, periodic-excess-return Sharpe, drawdown.

    Drawdown is signed (e.g. -25%). One observation has zero total return
    and drawdown; CAGR/volatility/Sharpe require more observations.
    """
    if not np.isfinite(risk_free_rate) or risk_free_rate <= -1:
        raise ValueError('risk_free_rate harus finite')
    if not np.isfinite(trading_days) or trading_days <= 0:
        raise ValueError('trading_days harus positif')
    result = dict.fromkeys(('total_return_pct', 'cagr_pct', 'volatility_pct',
                            'sharpe_ratio', 'max_drawdown_pct'), None)
    close = prepare_prices(prices)
    if close.empty:
        return result
    with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
        log_growth = np.log(close.iloc[-1]) - np.log(close.iloc[0])
        result['total_return_pct'] = np.expm1(log_growth) * 100
        result['max_drawdown_pct'] = (close / close.cummax() - 1).min() * 100
        days = (close.index[-1] - close.index[0]).days
        cagr = np.expm1(log_growth * 365.25 / days) if days > 0 else np.nan
        returns = close.pct_change(fill_method=None).dropna()
        volatility = returns.std(ddof=1) * np.sqrt(trading_days) if len(returns) >= 2 else np.nan
        result['cagr_pct'] = cagr * 100
        result['volatility_pct'] = volatility * 100
        if np.isfinite(volatility) and volatility > 1e-12:
            daily_rf = np.expm1(np.log1p(risk_free_rate) / trading_days)
            excess = returns - daily_rf
            result['sharpe_ratio'] = excess.mean() / returns.std(ddof=1) * np.sqrt(trading_days)
    return {key: float(value) if value is not None and np.isfinite(value) else None
            for key, value in result.items()}
