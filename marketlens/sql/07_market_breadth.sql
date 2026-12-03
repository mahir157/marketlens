-- Market breadth by day, across the stocks (benchmark excluded):
-- how many advance/decline, how many sit above their 50/200-day averages,
-- and how many set new 52-week closing highs or lows.
CREATE OR REPLACE TABLE market_breadth AS
SELECT
    f.date,
    COUNT(*)                                                         AS n_stocks,
    COUNT(*) FILTER (WHERE f.ret > 0)                                AS advancers,
    COUNT(*) FILTER (WHERE f.ret < 0)                                AS decliners,
    100.0 * COUNT(*) FILTER (WHERE f.close > f.sma_50)  / NULLIF(COUNT(f.sma_50), 0)  AS pct_above_sma50,
    100.0 * COUNT(*) FILTER (WHERE f.close > f.sma_200) / NULLIF(COUNT(f.sma_200), 0) AS pct_above_sma200,
    COUNT(*) FILTER (WHERE f.high_52w IS NOT NULL AND f.close >= f.high_52w) AS new_highs_52w,
    COUNT(*) FILTER (WHERE f.low_52w  IS NOT NULL AND f.close <= f.low_52w)  AS new_lows_52w
FROM price_features f
JOIN dim_ticker d ON d.ticker = f.ticker
WHERE NOT d.is_benchmark
GROUP BY f.date;
