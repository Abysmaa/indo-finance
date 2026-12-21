"""Conservative, observed-session, next-close proxy simulation with explicit costs."""
import numpy as np
import pandas as pd
from .metrics import prepare_prices, calculate_metrics
from .observations import observed_frame


def _news_at_cutoffs(news, cutoffs, window):
    columns = ['published_at', 'available_at', 'score']
    if news is None or len(news) == 0:
        return pd.DataFrame(columns=columns)
    if isinstance(news, pd.Series):
        if pd.api.types.is_numeric_dtype(news.index.dtype):
            raise ValueError('News index must be dated')
        frame = pd.DataFrame({'published_at': news.index, 'score': news.to_numpy()})
    else:
        frame = news.copy()
        if 'ticker' in frame and frame['ticker'].nunique() > 1:
            raise ValueError('Select one news instrument')
    published = pd.to_datetime(frame['published_at'], utc=True, errors='coerce')
    # Production data has fetched_at. Unknown publication/availability is excluded.
    raw = frame['available_at'].fillna(frame.get('fetched_at')) if 'available_at' in frame and 'fetched_at' in frame else frame.get('available_at', frame.get('fetched_at', frame['published_at']))
    available = pd.to_datetime(raw, utc=True, errors='coerce')
    frame['published_at'] = published
    frame['available_at'] = pd.concat([published, available], axis=1).max(axis=1)
    frame['score'] = pd.to_numeric(frame['score'], errors='coerce')
    valid = published.notna() & available.notna() & np.isfinite(frame['score']) & frame['score'].between(-1, 1)
    frame = frame.loc[valid].copy()
    if 'url' in frame:
        has_url = frame['url'].notna() & frame['url'].astype(str).str.len().gt(0)
        frame = pd.concat([frame.loc[has_url].drop_duplicates('url', keep='first'), frame.loc[~has_url]])
    frame=frame.sort_values('available_at')
    return frame[frame['available_at']<=cutoffs.max()] if len(cutoffs) else frame.iloc[:0]


def _portfolio_summary(values, dates, initial_capital, ledger, risk_free_rate):
    if len(values) == 0:
        return {'final_value': float(initial_capital), 'total_return_pct': 0., 'trades': 0,
                'net_cost': 0., 'fees': 0., 'slippage_cost': 0., 'cagr_pct': None,
                'volatility_pct': None, 'sharpe_ratio': None, 'max_drawdown_pct': None}
    series = pd.Series(values, index=dates, dtype=float)
    metrics = calculate_metrics(series, risk_free_rate)
    returns = pd.Series(np.r_[values[0]/initial_capital-1, np.array(values[1:])/np.array(values[:-1])-1])
    sd = returns.std(ddof=1) if len(returns)>1 else np.nan
    metrics['volatility_pct'] = float(sd*np.sqrt(252)*100) if np.isfinite(sd) else None
    metrics['sharpe_ratio'] = float((returns.mean()-np.expm1(np.log1p(risk_free_rate)/252))/sd*np.sqrt(252)) if np.isfinite(sd) and sd>1e-12 else None
    peak = np.maximum.accumulate(np.r_[initial_capital, values])
    dd = (np.r_[initial_capital, values] / peak - 1).min() * 100
    metrics.update(final_value=float(values[-1]), total_return_pct=(values[-1]/initial_capital-1)*100,
                   max_drawdown_pct=float(dd), trades=len(ledger),
                   fees=sum(r['fee'] for r in ledger), slippage_cost=sum(r['slippage_cost'] for r in ledger))
    metrics['net_cost'] = metrics['fees'] + metrics['slippage_cost']
    # CAGR includes entry costs relative to initial cash, over actual test span.
    days = (dates[-1]-dates[0]).days
    with np.errstate(over='ignore', invalid='ignore', divide='ignore'):
        cagr = np.expm1(np.log(values[-1]/initial_capital)*365.25/days)*100 if days else np.nan
    metrics['cagr_pct'] = float(cagr) if np.isfinite(cagr) else None
    for key,value in metrics.items():
        if isinstance(value,(float,np.floating)) and not np.isfinite(value):metrics[key]=None
    return metrics


def run_backtest(prices, news=None, initial_capital=10_000_000, sma_period=20,
                 sentiment_window=7, buy_threshold=.1, sell_threshold=-.1,
                 fee_bps=10., slippage_bps=5., min_news_days=5, risk_free_rate=.06):
    """Fractional all-in/all-out research proxy, not executable retail orders.

    Signals at conservative 16:30 WIB daily cutoff execute next verified observed
    session close. Eligibility=max(published_at, first_available_at/fetched_at).
    A fixture Series with no provenance explicitly assumes observed sessions;
    production DataFrames must carry session_verified. No-news sentiment is null.
    Calendar-window article mean; require min distinct eligible news dates.
    """
    if not np.isfinite(initial_capital) or initial_capital <= 0:
        raise ValueError('initial_capital must be positive and finite')
    for name, value in [('sma_period', sma_period), ('sentiment_window', sentiment_window), ('min_news_days', min_news_days)]:
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f'{name} must be a positive integer')
    if not (-1 <= sell_threshold <= buy_threshold <= 1):
        raise ValueError('Invalid sentiment thresholds')
    if not all(np.isfinite(v) and 0 <= v < 10000 for v in [fee_bps, slippage_bps]):
        raise ValueError('Costs must be finite bps in [0,10000)')
    if not np.isfinite(risk_free_rate) or risk_free_rate<=-1:
        raise ValueError('Invalid risk free rate')
    frame = observed_frame(prices, tradable=True) if isinstance(prices, pd.DataFrame) else None
    if frame is not None and not {'is_observed','session_verified','session_close_at'}.issubset(frame.columns):
        frame=frame.iloc[:0]  # unknown legacy metadata cannot authorize a fill
    close = prepare_prices(frame if frame is not None else prices)
    if not close.empty:
        with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
            if not np.isfinite((close/close.iloc[0])*initial_capital).all():
                raise ValueError('Unrepresentable portfolio ratio')
    cutoffs = pd.Series([(d+pd.Timedelta(hours=16, minutes=30)).tz_localize('Asia/Jakarta').tz_convert('UTC') for d in close.index], index=close.index, dtype='datetime64[ns, UTC]')
    if frame is not None and 'session_close_at' in frame and not frame.empty:
        explicit = frame.set_index('date')['session_close_at'].reindex(close.index)
        parsed = pd.to_datetime(explicit, utc=True, errors='coerce')
        # A verified row with missing cutoff cannot authorize an execution.
        valid = parsed.notna()
        close, cutoffs = close.loc[valid], parsed.loc[valid]
    eligible = _news_at_cutoffs(news, cutoffs, sentiment_window)
    curve = pd.DataFrame({'close': close})
    curve['sma'] = close.rolling(sma_period, min_periods=sma_period).mean()
    scores, counts, enough = [], [], []
    if len(eligible):
        times = pd.DatetimeIndex(eligible['available_at']).as_unit('ns').asi8
        cumulative = np.r_[0., eligible['score'].to_numpy(dtype=float).cumsum()]
        day_keys = eligible['available_at'].dt.tz_convert('Asia/Jakarta').dt.strftime('%Y-%m-%d').to_numpy()
        distinct_days = np.cumsum(np.r_[True, day_keys[1:] != day_keys[:-1]])
        for cutoff in cutoffs:
            right = int(np.searchsorted(times, cutoff.value, side='right'))
            left = int(np.searchsorted(times, (cutoff-pd.Timedelta(days=sentiment_window)).value, side='right'))
            count = right-left
            scores.append(float((cumulative[right]-cumulative[left])/count) if count else np.nan)
            counts.append(count)
            enough.append(bool(right and distinct_days[right-1]>=min_news_days))
    else:
        scores, counts, enough = [np.nan]*len(close), [0]*len(close), [False]*len(close)
    curve['sentiment'], curve['news_count'], curve['news_eligible'] = scores, counts, enough
    buy = (curve['sentiment'] > buy_threshold) & (close > curve['sma']) & curve['news_eligible']
    sell = (curve['sentiment'] < sell_threshold) | (close < curve['sma'])
    curve['signal'] = np.select([sell, buy], [-1, 1], default=0)
    fee_rate, slip = fee_bps/10000, slippage_bps/10000
    ledgers = {'strategy': [], 'buy_and_hold': []}
    portfolios = {}
    for strategy in ledgers:
        cash, qty, values, cash_values, quantities = float(initial_capital), 0., [], [], []
        for i, (day, price) in enumerate(close.items()):
            order = (1 if i == 0 else 0) if strategy == 'buy_and_hold' else (int(curve['signal'].iloc[i-1]) if i else 0)
            action = 'BUY' if order == 1 and qty == 0 else 'SELL' if order == -1 and qty > 0 else None
            if action:
                execution_price = float(price)*(1+slip if action == 'BUY' else 1-slip)
                with np.errstate(over='ignore', divide='ignore', invalid='ignore'):
                    traded = cash/(execution_price*(1+fee_rate)) if action == 'BUY' else qty
                    fee = traded*execution_price*fee_rate
                    cash = cash-traded*execution_price-fee if action == 'BUY' else cash+traded*execution_price-fee
                qty = traded if action == 'BUY' else 0.
                if not all(np.isfinite(v) for v in (cash, qty, fee)):
                    raise ValueError('Unrepresentable transaction')
                cash = max(0., float(cash))
                ledgers[strategy].append({'strategy': strategy, 'signal_date': close.index[i-1].date().isoformat() if i and strategy=='strategy' else None,
                    'signal_at': cutoffs.iloc[i-1].isoformat() if i and strategy=='strategy' else None,
                    'execution_date': day, 'execution_at': cutoffs.iloc[i].isoformat(), 'date': day,
                    'action': action, 'reference_price': float(price), 'price': execution_price,
                    'qty': float(traded), 'units': float(traded), 'fee': float(fee),
                    'slippage_cost': float(abs(execution_price-price)*traded), 'cash': cash, 'position_qty': float(qty)})
            value = cash+qty*price
            if not np.isfinite(value) or value <= 0:
                raise ValueError('Invalid portfolio equity')
            values.append(float(value)); cash_values.append(cash); quantities.append(qty)
        curve[strategy] = values
        if strategy == 'strategy':
            curve['cash'], curve['qty'], curve['position'] = cash_values, quantities, [int(q>0) for q in quantities]
        portfolios[strategy] = _portfolio_summary(values, close.index, initial_capital, ledgers[strategy], risk_free_rate)
    ledger_columns = ['strategy','signal_date','signal_at','execution_date','execution_at','date','action','reference_price','price','qty','units','fee','slippage_cost','cash','position_qty']
    news_days = eligible['available_at'].dt.date.nunique() if len(eligible) else 0
    blocked = 'No verified observed sessions; futures/unknown closes cannot authorize fills.' if close.empty and prices is not None and len(prices) else None
    return {'curve': curve, 'trades': pd.DataFrame(ledgers['strategy'], columns=ledger_columns),
            'baseline_trades': pd.DataFrame(ledgers['buy_and_hold'], columns=ledger_columns), 'summary': portfolios,
            'methodology': {'proxy_simulation': True, 'fee_bps': fee_bps, 'slippage_bps': slippage_bps,
                'news_days': int(news_days), 'min_news_days': min_news_days, 'news_sufficient': news_days >= min_news_days,
                'news_first_available': eligible['available_at'].min().isoformat() if len(eligible) else None,
                'news_last_available': eligible['available_at'].max().isoformat() if len(eligible) else None,
                'blocked_reason': blocked, 'cutoff': '16:30 Asia/Jakarta for IDX; explicit verified close otherwise',
                'sizing': 'all-in fractional; no lot/margin/roll/tax model; no forced final liquidation'}}
