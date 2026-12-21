-- Percentage-point difference on identical observed start/end dates; NOT alpha.
WITH matched AS (
 SELECT s.ticker,s.date,s.close stock_close,b.close benchmark_close
 FROM price_observations s JOIN price_observations b ON s.date=b.date AND b.ticker='^JKSE'
 WHERE s.ticker IN ('BBCA.JK','BBRI.JK','BMRI.JK') AND s.is_observed=1 AND b.is_observed=1
 AND s.date BETWEEN :start AND :end
), ranked AS (
 SELECT *,ROW_NUMBER() OVER(PARTITION BY ticker ORDER BY date) first_rank,
 ROW_NUMBER() OVER(PARTITION BY ticker ORDER BY date DESC) last_rank FROM matched
), endpoints AS (
 SELECT ticker,COUNT(*) matched_observations,MIN(date) start,MAX(date) end,
 MAX(CASE WHEN first_rank=1 THEN stock_close END) s0,MAX(CASE WHEN last_rank=1 THEN stock_close END) s1,
 MAX(CASE WHEN first_rank=1 THEN benchmark_close END) b0,MAX(CASE WHEN last_rank=1 THEN benchmark_close END) b1
 FROM ranked GROUP BY ticker
)
SELECT ticker,'^JKSE' benchmark,matched_observations,start,end,
 CASE WHEN matched_observations>=2 THEN 100.0*(s1/NULLIF(s0,0)-1) END asset_return_pct,
 CASE WHEN matched_observations>=2 THEN 100.0*(b1/NULLIF(b0,0)-1) END benchmark_return_pct,
 CASE WHEN matched_observations>=2 THEN 100.0*((s1/NULLIF(s0,0))-(b1/NULLIF(b0,0))) END relative_return_pp
FROM endpoints ORDER BY ticker;
