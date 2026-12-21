-- Read-only. Parameters: :start, :end, :as_of (ISO dates).
WITH assets(ticker) AS (VALUES('BBCA.JK'),('BBRI.JK'),('BMRI.JK'),('^JKSE'),('GC=F')),
quality AS (
 SELECT ticker, COUNT(*) AS observations, MIN(date) first_date, MAX(date) last_date,
 SUM(CASE WHEN close IS NULL OR close<=0 OR abs(close)>1.7976931348623157e308 THEN 1 ELSE 0 END) invalid_prices,
 SUM(CASE WHEN date(date) IS NULL OR observed_date<>date OR date>:as_of THEN 1 ELSE 0 END) invalid_dates,
 SUM(CASE WHEN session_verified<>1 OR session_close_at IS NULL THEN 1 ELSE 0 END) unverified_sessions,
 SUM(CASE WHEN source='' OR source_symbol='' OR unit='' OR fetched_at IS NULL THEN 1 ELSE 0 END) missing_metadata,
 SUM(CASE WHEN fx_date>date THEN 1 ELSE 0 END) future_fx
 FROM price_observations WHERE date BETWEEN :start AND :end GROUP BY ticker
), legacy AS (
 SELECT ticker,COUNT(*) legacy_unknown FROM price_history_legacy
 WHERE date BETWEEN :start AND :end AND (observed_date IS NULL OR ticker='GC=F') GROUP BY ticker
)
SELECT a.ticker,COALESCE(q.observations,0) observations,q.first_date,q.last_date,
 COALESCE(q.invalid_prices,0) invalid_prices,COALESCE(q.invalid_dates,0) invalid_dates,
 COALESCE(q.unverified_sessions,0) unverified_sessions,COALESCE(q.missing_metadata,0) missing_metadata,
 COALESCE(q.future_fx,0) future_fx,COALESCE(l.legacy_unknown,0) legacy_unknown
FROM assets a LEFT JOIN quality q USING(ticker) LEFT JOIN legacy l USING(ticker) ORDER BY a.ticker;
