"""Portfolio BI views derived only from observed instrument calendars."""
import numpy as np
import pandas as pd
from .metrics import calculate_metrics, prepare_prices
from .observations import observed_frame, ASSET_TICKERS
from .backtester import run_backtest


def period_performance(prices, start, end, frequency='M', as_of=None):
    if frequency not in ('M', 'Y'):
        raise ValueError('Frequency must be M or Y')
    prices = observed_frame(prices)
    columns = ['ticker','period','return_pct','observations','last_observed','previous_observed','range_incomplete','insufficient']
    result = []
    reference=pd.Timestamp(as_of if as_of is not None else pd.Timestamp.now(tz='Asia/Jakarta').date()).normalize()
    for ticker, frame in prices.groupby('ticker') if not prices.empty else []:
        series = prepare_prices(frame)
        series = series.loc[pd.Timestamp(start):pd.Timestamp(end)]
        calendar = pd.period_range(pd.Timestamp(start), pd.Timestamp(end), freq=frequency)
        periods = series.index.to_period(frequency)
        closes = series.groupby(periods).last().reindex(calendar)
        counts = series.groupby(periods).size().reindex(calendar, fill_value=0)
        dates = pd.Series(series.index, index=periods).groupby(level=0).last().reindex(calendar)
        returns = closes.pct_change(fill_method=None)*100
        for i, period in enumerate(calendar):
            value = returns.iloc[i]
            result.append({'ticker': ticker, 'period': str(period),
                'return_pct': float(value) if np.isfinite(value) else None,
                'observations': int(counts.iloc[i]), 'last_observed': dates.iloc[i].date().isoformat() if pd.notna(dates.iloc[i]) else None,
                'previous_observed': dates.iloc[i-1].date().isoformat() if i and pd.notna(dates.iloc[i-1]) else None,
                'range_incomplete': bool(pd.Timestamp(start)>period.start_time or pd.Timestamp(end).normalize()<period.end_time.normalize()
                                         or period.start_time<=reference<period.end_time.normalize()),
                'insufficient': bool(counts.iloc[i]<2 or i == 0 or counts.iloc[i-1]==0)})
    return pd.DataFrame(result, columns=columns)


def benchmark_comparison(prices):
    prices = observed_frame(prices)
    rows = []
    for ticker in ('BBCA.JK','BBRI.JK','BMRI.JK'):
        stock = prepare_prices(prices[prices.ticker == ticker]) if not prices.empty else pd.Series(dtype=float)
        benchmark = prepare_prices(prices[prices.ticker == '^JKSE']) if not prices.empty else pd.Series(dtype=float)
        pair = pd.concat([stock.rename('stock'),benchmark.rename('benchmark')],axis=1).dropna()
        a = b = None
        if len(pair)>=2:
            a = float((pair.stock.iloc[-1]/pair.stock.iloc[0]-1)*100)
            b = float((pair.benchmark.iloc[-1]/pair.benchmark.iloc[0]-1)*100)
        rows.append({'ticker':ticker,'benchmark':'^JKSE','matched_observations':len(pair),
                     'start':pair.index[0].date().isoformat() if len(pair) else None,
                     'end':pair.index[-1].date().isoformat() if len(pair) else None,
                     'asset_return_pct':a,'benchmark_return_pct':b,'relative_return_pp':a-b if a is not None else None})
    return pd.DataFrame(rows)


def correlations(prices, minimum=20):
    prices = observed_frame(prices)
    rows = []
    for a in ASSET_TICKERS:
        for b in ASSET_TICKERS:
            x = prepare_prices(prices[prices.ticker==a]) if not prices.empty else pd.Series(dtype=float)
            y = prepare_prices(prices[prices.ticker==b]) if not prices.empty else pd.Series(dtype=float)
            pair = pd.concat([x.rename('a'),y.rename('b')],axis=1).dropna()
            returns = pair.pct_change(fill_method=None).replace([np.inf,-np.inf],np.nan).dropna()
            value = None
            if len(returns)>=minimum and returns.a.std(ddof=1)>1e-12 and returns.b.std(ddof=1)>1e-12:
                value = float(returns.a.corr(returns.b))
                if not np.isfinite(value): value = None
            rows.append({'asset_a':a,'asset_b':b,'correlation':value,'matched_returns':len(returns),'minimum_required':minimum,
                         'start':pair.index[0].date().isoformat() if len(pair) else None,
                         'end':pair.index[-1].date().isoformat() if len(pair) else None})
    return pd.DataFrame(rows)


def drawdowns(prices):
    timeline, episodes = [], []
    prices = observed_frame(prices)
    for ticker, frame in prices.groupby('ticker') if not prices.empty else []:
        series = prepare_prices(frame)
        peak = -np.inf; peak_day = None; episode = None
        for day, value in series.items():
            if value >= peak:
                if episode:
                    episode['recovery_date']=day.date().isoformat(); episodes.append(episode); episode=None
                peak, peak_day = value, day
            dd = float((value/peak-1)*100)
            timeline.append({'ticker':ticker,'date':day.date().isoformat(),'drawdown_pct':dd,'close':float(value)})
            if dd < 0 and episode is None:
                episode={'ticker':ticker,'peak_date':peak_day.date().isoformat(),'trough_date':day.date().isoformat(),'depth_pct':dd,'recovery_date':None}
            if episode and dd < episode['depth_pct']:
                episode.update(trough_date=day.date().isoformat(),depth_pct=dd)
        if episode: episodes.append(episode)
    return pd.DataFrame(timeline,columns=['ticker','date','drawdown_pct','close']),pd.DataFrame(episodes,columns=['ticker','peak_date','trough_date','depth_pct','recovery_date'])


def coverage(prices, start, end):
    raw = prices
    prices = observed_frame(prices)
    rows = []
    for ticker in ASSET_TICKERS:
        group = prices[prices.ticker==ticker] if not prices.empty else prices
        count = len(group)
        unknown = len(raw[(raw.ticker==ticker)])-count if not raw.empty else 0
        age=(pd.Timestamp(end).normalize()-group.date.max().normalize()).days if count else None
        rows.append({'ticker':ticker,'observations':count,'excluded_rows':unknown,
            'days_before_requested_end':age,
            'freshness_status':'missing' if not count else 'older_than_requested_end' if age>4 else 'near_requested_end; exchange delay unverified',
            'first_date':group.date.min().date().isoformat() if count else None,
            'last_date':group.date.max().date().isoformat() if count else None,
            'unverified_sessions':int((~group.session_verified.astype(bool)).sum()) if count and 'session_verified' in group else 0,
            'carried_fx_observations':int(group.fx_status.eq('carried_reference').sum()) if count and 'fx_status' in group else 0,
            'completeness':'Exchange holiday calendar not independently verified; observed counts only',
            'short_window':count<60,'requested_start':str(pd.Timestamp(start).date()),'requested_end':str(pd.Timestamp(end).date())})
    return pd.DataFrame(rows)


def insights(prices, news, mode):
    rows = [{'ticker':t,**calculate_metrics(g)} for t,g in observed_frame(prices).groupby('ticker')] if not prices.empty else []
    valid = [r for r in rows if r['total_return_pct'] is not None]
    statements = []
    if valid:
        best=max(valid,key=lambda r:r['total_return_pct']); worst=min(valid,key=lambda r:r['max_drawdown_pct'] or 0)
        statements += [f"{best['ticker']} has the highest measured own-calendar return ({best['total_return_pct']:.2f}%). Different coverage may limit comparison.",
                       f"{worst['ticker']} has the deepest measured drawdown ({worst['max_drawdown_pct']:.2f}%). This is descriptive, not a forecast."]
    else: statements.append('No eligible observed prices in the selected period; performance cannot be inferred.')
    statements.append(f'{len(news)} cached news items in the selected period. No-news and neutral are distinct; publication is not proof of historical availability.')
    if not news.empty and 'label' in news:
        counts=news.label.value_counts()
        statements.append('Headline label distribution: '+', '.join(f'{label} {int(counts.get(label,0))}' for label in ('Positif','Netral','Negatif'))+'. Lexicon descriptions are not price predictions.')
    for row in benchmark_comparison(prices).to_dict('records'):
        if row['relative_return_pp'] is not None:
            statements.append(f"{row['ticker']} minus IHSG: {row['relative_return_pp']:+.2f} percentage points on {row['matched_observations']} common observations ({row['start']} to {row['end']}); not alpha.")
    observed=observed_frame(prices)
    statements.append(f'{len(observed)} genuine provider observations across {observed.ticker.nunique() if not observed.empty else 0}/5 assets; exchange-calendar completeness is unverified.')
    if mode=='demo': statements.insert(0,'SYNTHETIC DEMO: all prices and headlines in this case study are generated, not market results.')
    return statements


def strategy_research(prices, news, **parameters):
    scenarios = []
    for fee, slip in ((0.,0.),(10.,5.),(25.,10.)):
        result=run_backtest(prices,news,**{**parameters,'fee_bps':fee,'slippage_bps':slip})
        scenarios.append({'fee_bps':fee,'slippage_bps':slip,**result['summary']['strategy']})
    frame=observed_frame(prices,tradable=True)
    n=len(frame); splits=[]
    for label,left,right in [('train',0,int(n*.6)),('validation',int(n*.6),int(n*.8)),('test',int(n*.8),n)]:
        segment=frame.iloc[left:right]
        result=run_backtest(segment,news,**parameters)
        splits.append({'split':label,'observations':len(segment),
                       'start':segment.date.min().date().isoformat() if len(segment) else None,
                       'end':segment.date.max().date().isoformat() if len(segment) else None,
                       'insufficient':len(segment)<60 or not result['methodology']['news_sufficient'],
                       **result['summary']['strategy']})
    return {'scenarios':scenarios,'splits':splits,
            'protocol':'Fixed 60/20/20 chronological split, no automatic fitting or optimization. Each segment restarts cash/SMA warmup. UI parameter changes are exploratory; test results are not an untouched holdout after inspection.'}
