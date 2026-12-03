-- One row per ticker: the latest state of everything the dashboard's screener
-- and overview need. Period returns count trading days (1w=5, 1m=21, 3m=63,
-- 6m=126, 1y=252); YTD is measured from the last close of the prior year.
CREATE OR REPLACE TABLE stock_snapshot AS
WITH latest AS (
    SELECT MAX(date) AS d FROM price_features
),
returns AS (
    SELECT
        f.ticker,
        f.date AS as_of,
        f.close,
        f.ret                                       AS ret_1d,
        f.close / LAG(f.close, 5)   OVER w - 1      AS ret_1w,
        f.close / LAG(f.close, 21)  OVER w - 1      AS ret_1m,
        f.close / LAG(f.close, 63)  OVER w - 1      AS ret_3m,
        f.close / LAG(f.close, 126) OVER w - 1      AS ret_6m,
        f.close / LAG(f.close, 252) OVER w - 1      AS ret_1y,
        f.sma_20, f.sma_50, f.sma_200,
        f.high_52w, f.low_52w, f.drawdown, f.dollar_volume_20d, f.vol_30d
    FROM price_features f
    WINDOW w AS (PARTITION BY f.ticker ORDER BY f.date)
    QUALIFY ROW_NUMBER() OVER (PARTITION BY f.ticker ORDER BY f.date DESC) = 1
),
ytd_base AS (
    SELECT ticker, ARG_MAX(close, date) AS base_close
    FROM price_features
    WHERE date < DATE_TRUNC('year', (SELECT d FROM latest))
    GROUP BY ticker
),
last_year AS (               -- the most recent 252 trading days per ticker
    SELECT ticker, date, ret, close
    FROM price_features
    QUALIFY ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY date DESC) <= 252
),
year_dd AS (
    SELECT ticker, MIN(dd) AS max_dd_1y
    FROM (SELECT ticker, close / MAX(close) OVER (PARTITION BY ticker ORDER BY date) - 1 AS dd FROM last_year)
    GROUP BY ticker
),
year_vol AS (
    SELECT ticker,
           CASE WHEN COUNT(ret) >= 200 THEN STDDEV_SAMP(ret) * SQRT(252) END AS vol_1y
    FROM last_year
    GROUP BY ticker
),
latest_beta AS (
    SELECT ticker, beta_252d AS beta_1y, corr_252d AS corr_1y
    FROM rolling_beta
    QUALIFY ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY date DESC) = 1
),
latest_ind AS (
    SELECT ticker, rsi14, macd, macd_signal, macd_hist
    FROM indicators
    QUALIFY ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY date DESC) = 1
)
SELECT
    r.ticker,
    d.name,
    d.sector,
    d.is_benchmark,
    r.as_of,
    r.close,
    r.ret_1d, r.ret_1w, r.ret_1m, r.ret_3m, r.ret_6m,
    r.close / y.base_close - 1                         AS ret_ytd,
    r.ret_1y,
    v.vol_1y,
    dd.max_dd_1y,
    b.beta_1y,
    b.corr_1y,
    i.rsi14,
    i.macd, i.macd_signal, i.macd_hist,
    r.sma_50, r.sma_200,
    r.close > r.sma_50                                 AS above_sma_50,
    r.close > r.sma_200                                AS above_sma_200,
    r.high_52w, r.low_52w,
    r.close / r.high_52w - 1                           AS pct_from_high_52w,
    r.close / r.low_52w  - 1                           AS pct_above_low_52w,
    r.drawdown                                         AS drawdown_from_peak,
    r.dollar_volume_20d
FROM returns r
JOIN dim_ticker d      ON d.ticker = r.ticker
LEFT JOIN ytd_base y   ON y.ticker = r.ticker
LEFT JOIN year_vol v   ON v.ticker = r.ticker
LEFT JOIN year_dd dd   ON dd.ticker = r.ticker
LEFT JOIN latest_beta b ON b.ticker = r.ticker
LEFT JOIN latest_ind i ON i.ticker = r.ticker;
