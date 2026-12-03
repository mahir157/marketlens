-- Compounded monthly returns per ticker. The first (partial) month of each
-- ticker's history is dropped; the current month is kept and flagged.
CREATE OR REPLACE TABLE monthly_returns AS
WITH m AS (
    SELECT
        ticker,
        CAST(DATE_TRUNC('month', date) AS DATE) AS month_start,
        EXP(SUM(log_ret)) - 1                   AS ret
    FROM daily_returns
    WHERE log_ret IS NOT NULL
    GROUP BY ticker, DATE_TRUNC('month', date)
)
SELECT
    ticker,
    month_start,
    CAST(EXTRACT(year  FROM month_start) AS INTEGER) AS year,
    CAST(EXTRACT(month FROM month_start) AS INTEGER) AS month,
    ret,
    month_start = (SELECT CAST(DATE_TRUNC('month', MAX(date)) AS DATE) FROM daily_returns) AS is_partial
FROM m
QUALIFY month_start > MIN(month_start) OVER (PARTITION BY ticker);
