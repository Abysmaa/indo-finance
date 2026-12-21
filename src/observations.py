"""Observation/session provenance, deliberately separate from comparison filling."""
import numpy as np
import pandas as pd

ASSET_TICKERS = ('BBCA.JK', 'BBRI.JK', 'BMRI.JK', '^JKSE', 'GC=F')


def observed_frame(frame, tradable=False):
    if frame is None:
        return pd.DataFrame(columns=['date', 'close'])
    result = frame.copy()
    if result.empty:
        return result
    if 'date' not in result:
        if not isinstance(result.index, pd.DatetimeIndex):
            raise ValueError('A dated observation frame is required')
        result = result.rename_axis('date').reset_index()
    if 'is_observed' in result:
        result = result[result['is_observed'].fillna(False).astype(bool)]
    elif 'observed_date' in result:
        # Legacy equality alone cannot prove a futures session: old gold rows
        # used min(gold_date, fx_date). Keep those rows out of observed analytics.
        known = result['observed_date'].notna()
        known &= pd.to_datetime(result['date'], errors='coerce').dt.strftime('%Y-%m-%d').eq(result['observed_date'])
        if 'ticker' in result:
            known &= result['ticker'].ne('GC=F')
        result = result[known]
    if tradable and 'session_verified' in result:
        result = result[result['session_verified'].fillna(False).astype(bool)]
    if 'date' in result:
        result['date'] = pd.to_datetime(result['date'], errors='coerce')
        result = result[result['date'].notna()]
    result['close'] = pd.to_numeric(result['close'], errors='coerce')
    result = result[np.isfinite(result['close']) & (result['close'] > 0)]
    keys = ['ticker', 'date'] if 'ticker' in result else ['date']
    return result.sort_values('date').drop_duplicates(keys, keep='last')


def comparison_prices(frame):
    """Forward-fill is visualization-only; never returned as observations."""
    observed = observed_frame(frame)
    if observed.empty:
        return pd.DataFrame(index=pd.DatetimeIndex([], name='date'))
    return observed.pivot(index='date', columns='ticker', values='close').sort_index().ffill()


def session_metadata(ticker, day, source):
    """Conservative cutoff after IDX closing auction; futures need verified labels.

    Archive GC=F dates include Sunday labels with no exchange-close timestamp.
    Do not repair them by guessing or permit executions on them.
    """
    day = pd.Timestamp(day).normalize()
    idx = ticker in ASSET_TICKERS[:4]
    verified = idx and day.dayofweek < 5
    cutoff = (day + pd.Timedelta(hours=16, minutes=30)).tz_localize('Asia/Jakarta').tz_convert('UTC') if verified else None
    return {'session_verified': int(verified),
            'session_close_at': cutoff.isoformat() if cutoff is not None else None,
            'calendar_note': 'IDX provider observation; conservative 16:30 WIB cutoff' if verified else
                             'Close/session label unverified; descriptive analytics only, no execution'}
