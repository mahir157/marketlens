-- Per-day features: moving averages, rolling volatility, drawdown, 52-week range.
-- A rolling statistic is NULL until its full window is available, so a short
-- history never produces a misleadingly "complete" number.
CREATE OR REPLACE TABLE price_features AS
SELECT
    p.ticker,
    p.date,
    p.open, p.high, p.low, p.close, p.volume,
    r.ret,

    CASE WHEN COUNT(p.close) OVER w20  = 20  THEN AVG(p.close) OVER w20  END AS sma_20,
    CASE WHEN COUNT(p.close) OVER w50  = 50  THEN AVG(p.close) OVER w50  END AS sma_50,
    CASE WHEN COUNT(p.close) OVER w200 = 200 THEN AVG(p.close) OVER w200 END AS sma_200,

    -- 30-day realised volatility, annualised (sample std dev x sqrt(252))
    CASE WHEN COUNT(r.ret) OVER w30 = 30 THEN STDDEV_SAMP(r.ret) OVER w30 * SQRT(252) END AS vol_30d,

    -- Drawdown from the highest close in the loaded history
    MAX(p.close) OVER wall                    AS running_peak,
    p.close / MAX(p.close) OVER wall - 1      AS drawdown,

    -- 52-week (252 trading day) closing range
    CASE WHEN COUNT(p.close) OVER w252 = 252 THEN MAX(p.close) OVER w252 END AS high_52w,
    CASE WHEN COUNT(p.close) OVER w252 = 252 THEN MIN(p.close) OVER w252 END AS low_52w,

    CASE WHEN COUNT(p.close) OVER w20 = 20 THEN AVG(p.close * p.volume) OVER w20 END AS dollar_volume_20d,
    COUNT(p.close) OVER wall                  AS n_obs
FROM prices_adj p
JOIN daily_returns r ON r.ticker = p.ticker AND r.date = p.date
WINDOW
    w20  AS (PARTITION BY p.ticker ORDER BY p.date ROWS BETWEEN 19  PRECEDING AND CURRENT ROW),
    w30  AS (PARTITION BY p.ticker ORDER BY p.date ROWS BETWEEN 29  PRECEDING AND CURRENT ROW),
    w50  AS (PARTITION BY p.ticker ORDER BY p.date ROWS BETWEEN 49  PRECEDING AND CURRENT ROW),
    w200 AS (PARTITION BY p.ticker ORDER BY p.date ROWS BETWEEN 199 PRECEDING AND CURRENT ROW),
    w252 AS (PARTITION BY p.ticker ORDER BY p.date ROWS BETWEEN 251 PRECEDING AND CURRENT ROW),
    wall AS (PARTITION BY p.ticker ORDER BY p.date ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW);
