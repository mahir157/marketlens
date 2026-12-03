-- Rolling 252-day beta and correlation versus the benchmark.
-- beta = cov(stock, benchmark) / var(benchmark), over the trailing 252 paired returns.
CREATE OR REPLACE TABLE rolling_beta AS
WITH paired AS (
    SELECT r.ticker, r.date, r.ret, b.ret AS bench_ret
    FROM daily_returns r
    JOIN daily_returns b ON b.ticker = '{benchmark}' AND b.date = r.date
    WHERE r.ret IS NOT NULL AND b.ret IS NOT NULL
)
SELECT
    ticker,
    date,
    CASE WHEN COUNT(*) OVER w = 252 THEN COVAR_SAMP(ret, bench_ret) OVER w / VAR_SAMP(bench_ret) OVER w END AS beta_252d,
    CASE WHEN COUNT(*) OVER w = 252 THEN CORR(ret, bench_ret) OVER w END AS corr_252d
FROM paired
WINDOW w AS (PARTITION BY ticker ORDER BY date ROWS BETWEEN 251 PRECEDING AND CURRENT ROW);
