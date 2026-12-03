-- Daily simple and log returns on adjusted closes.
CREATE OR REPLACE TABLE daily_returns AS
SELECT
    ticker,
    date,
    close,
    close / LAG(close) OVER w - 1     AS ret,
    LN(close / LAG(close) OVER w)     AS log_ret
FROM prices_adj
WINDOW w AS (PARTITION BY ticker ORDER BY date);
