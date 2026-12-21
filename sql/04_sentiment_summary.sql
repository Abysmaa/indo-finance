-- Aggregate news before joining assets. Never join individual price/news rows.
WITH assets(ticker) AS (VALUES('BBCA.JK'),('BBRI.JK'),('BMRI.JK'),('^JKSE'),('GC=F')),
news AS (
 SELECT ticker,COUNT(*) news_count,AVG(score) mean_score,
 SUM(CASE WHEN label='Positif' THEN 1 ELSE 0 END) positive,
 SUM(CASE WHEN label='Netral' THEN 1 ELSE 0 END) neutral,
 SUM(CASE WHEN label='Negatif' THEN 1 ELSE 0 END) negative,
 MIN(published_at) first_published,MAX(published_at) last_published
 FROM news_sentiment WHERE date(published_at,'+7 hours') BETWEEN :start AND :end GROUP BY ticker
)
SELECT a.ticker,COALESCE(n.news_count,0) news_count,n.mean_score,
 COALESCE(n.positive,0) positive,COALESCE(n.neutral,0) neutral,COALESCE(n.negative,0) negative,
 CASE WHEN n.news_count IS NULL THEN 'no_news' ELSE 'news_available' END coverage,
 n.first_published,n.last_published
FROM assets a LEFT JOIN news n USING(ticker) ORDER BY a.ticker;
