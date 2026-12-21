-- Own observed calendars; these returns need not have common start/end dates.
WITH ordered AS (
 SELECT *,ROW_NUMBER() OVER(PARTITION BY ticker ORDER BY date) first_rank,
 ROW_NUMBER() OVER(PARTITION BY ticker ORDER BY date DESC) last_rank,
 MAX(close) OVER(PARTITION BY ticker ORDER BY date ROWS UNBOUNDED PRECEDING) running_peak
 FROM price_observations WHERE date BETWEEN :start AND :end AND is_observed=1
 AND ticker IN ('BBCA.JK','BBRI.JK','BMRI.JK','^JKSE','GC=F')
), summary AS (
 SELECT ticker,COUNT(*) observations,MIN(date) first_date,MAX(date) last_date,
 MAX(CASE WHEN first_rank=1 THEN close END) first_close,
 MAX(CASE WHEN last_rank=1 THEN close END) last_close,
 MIN(100.0*(close/NULLIF(running_peak,0)-1)) max_drawdown_pct
 FROM ordered GROUP BY ticker
)
SELECT *,100.0*(last_close/NULLIF(first_close,0)-1) total_return_pct FROM summary ORDER BY ticker;
