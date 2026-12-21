-- Consecutive calendar periods. No forward-fill, no return across a missing month.
WITH RECURSIVE months(period) AS (
 SELECT strftime('%Y-%m',:start) UNION ALL
 SELECT strftime('%Y-%m',date(period||'-01','+1 month')) FROM months
 WHERE period<strftime('%Y-%m',:end)
), prices AS (
 SELECT * FROM price_observations WHERE date BETWEEN :start AND :end
 AND ticker IN ('BBCA.JK','BBRI.JK','BMRI.JK','^JKSE','GC=F') AND is_observed=1
), ranked AS (
 SELECT ticker,date,close,strftime('%Y-%m',date) period,
 ROW_NUMBER() OVER(PARTITION BY ticker,strftime('%Y-%m',date) ORDER BY date DESC) rn,
 COUNT(*) OVER(PARTITION BY ticker,strftime('%Y-%m',date)) observations FROM prices
), grid AS (
 SELECT a.ticker,m.period,r.close,r.date last_observed,COALESCE(r.observations,0) observations
 FROM (SELECT DISTINCT ticker FROM prices) a CROSS JOIN months m
 LEFT JOIN ranked r ON r.ticker=a.ticker AND r.period=m.period AND r.rn=1
), lagged AS (
 SELECT *,LAG(close) OVER(PARTITION BY ticker ORDER BY period) previous_close,
 LAG(last_observed) OVER(PARTITION BY ticker ORDER BY period) previous_observed FROM grid
)
SELECT ticker,period,100.0*(close/NULLIF(previous_close,0)-1) return_pct,observations,
 last_observed,previous_observed,
 CASE WHEN :start>period||'-01' OR :end<date(period||'-01','+1 month','-1 day')
 OR (:as_of>=period||'-01' AND :as_of<date(period||'-01','+1 month','-1 day')) THEN 1 ELSE 0 END range_incomplete,
 CASE WHEN observations<2 OR previous_close IS NULL THEN 1 ELSE 0 END insufficient
FROM lagged ORDER BY ticker,period;
