"""Buy & hold versus sentiment + SMA, with next-session close execution."""
import numpy as np
import pandas as pd

from .metrics import prepare_prices


def _sentiment(prices, news, window):
    """Daily Jakarta news means, zero on no-news days; calendar rolling mean.

    News accepts a dated score Series or published_at/score DataFrame, already
    filtered to one instrument. Invalid dates/scores are ignored. News on a
    nontrading day contributes to the following session's rolling window.
    """
    if news is None or len(news) == 0:
        return pd.Series(0.0, index=prices.index)
    if isinstance(news, pd.DataFrame):
        if 'ticker' in news and news['ticker'].nunique() > 1:
            raise ValueError('Pilih berita untuk satu ticker')
        scores = pd.to_numeric(news['score'], errors='coerce').to_numpy()
        dates = pd.to_datetime(news['published_at'], errors='coerce', utc=True)
    elif isinstance(news, pd.Series):
        if pd.api.types.is_numeric_dtype(news.index.dtype):
            raise ValueError('Index sentimen harus berupa tanggal')
        scores = pd.to_numeric(news, errors='coerce').to_numpy()
        dates = pd.to_datetime(news.index, errors='coerce', utc=True)
    else:
        raise ValueError('Berita harus Series bertanggal atau DataFrame published_at/score')
    dates = pd.DatetimeIndex(dates).tz_convert('Asia/Jakarta').tz_localize(None).normalize()
    daily = pd.Series(scores, index=dates, dtype=float)
    daily = daily[~daily.index.isna() & np.isfinite(daily) & daily.between(-1, 1)]
    daily = daily.groupby(level=0).mean()
    calendar = pd.date_range(prices.index[0] - pd.Timedelta(days=window - 1), prices.index[-1])
    return daily.reindex(calendar, fill_value=0).rolling(window, min_periods=1).mean().reindex(prices.index)


def run_backtest(prices, news=None, initial_capital=10_000_000,
                 sma_period=20, sentiment_window=7,
                 buy_threshold=0.1, sell_threshold=-0.1):
    """Return daily curves, an execution ledger, and per-strategy summaries.

    All-in/all-out, fractional units, no fees/slippage/cash interest. Each buy
    or sell counts as one trade; open positions are marked to market at the
    end without forced liquidation. Strict threshold comparisons; sell has
    priority. Signals computed at close t execute at close t+1, earning price
    changes only after execution. Missing SMA blocks entries, not sentiment
    exits. Empty input returns empty curves and unchanged starting capital.
    """
    if not np.isfinite(initial_capital) or initial_capital <= 0:
        raise ValueError('initial_capital harus positif dan finite')
    for name, value in (('sma_period', sma_period), ('sentiment_window', sentiment_window)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f'{name} harus integer positif')
    if not (np.isfinite(buy_threshold) and np.isfinite(sell_threshold)
            and -1 <= sell_threshold <= buy_threshold <= 1):
        raise ValueError('Threshold harus -1 <= sell <= buy <= 1')
    close = prepare_prices(prices)
    # Reject unrepresentable ratios instead of emitting infinite portfolio values.
    if not close.empty:
        with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
            baseline_values = (close / close.iloc[0]) * initial_capital
        if not np.isfinite(baseline_values).all():
            raise ValueError('Rasio harga/modal melampaui rentang numerik backtest')
    curve = pd.DataFrame({'close': close})
    curve['sma'] = close.rolling(sma_period, min_periods=sma_period).mean()
    curve['sentiment'] = _sentiment(close, news, sentiment_window) if not close.empty else pd.Series(dtype=float)
    buy = (curve['sentiment'] > buy_threshold) & (close > curve['sma'])
    sell = (curve['sentiment'] < sell_threshold) | (close < curve['sma'])
    curve['signal'] = np.select([sell, buy], [-1, 1], default=0)
    orders = curve['signal'].shift(1, fill_value=0)
    cash, units = float(initial_capital), 0.0
    values, positions, ledger = [], [], []
    for day, price in close.items():
        action = None
        if orders.loc[day] == -1 and units > 0:
            traded_units = units
            cash, units, action = units * price, 0.0, 'SELL'
        elif orders.loc[day] == 1 and units == 0:
            with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
                units = cash / price
            if not np.isfinite(units):
                raise ValueError('Jumlah unit melampaui rentang numerik backtest')
            cash, action = 0.0, 'BUY'
            traded_units = units
        if action:
            ledger.append({'date': day, 'action': action, 'price': price, 'units': traded_units})
        with np.errstate(over='ignore', invalid='ignore'):
            value = cash + units * price
        if not np.isfinite(value):
            raise ValueError('Nilai portofolio melampaui rentang numerik backtest')
        values.append(value)
        positions.append(int(units > 0))
    curve['position'] = positions
    curve['strategy'] = values
    curve['buy_and_hold'] = baseline_values if not close.empty else pd.Series(dtype=float)
    summary = {}
    for name in ('buy_and_hold', 'strategy'):
        final = float(curve[name].iloc[-1]) if not curve.empty else float(initial_capital)
        summary[name] = {'final_value': final,
                         'total_return_pct': (final / initial_capital - 1) * 100,
                         'trades': int(not close.empty) if name == 'buy_and_hold' else len(ledger)}
    return {'curve': curve, 'trades': pd.DataFrame(ledger, columns=['date', 'action', 'price', 'units']),
            'summary': summary}
