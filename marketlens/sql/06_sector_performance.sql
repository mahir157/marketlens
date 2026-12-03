-- Equal-weighted average return of each sector's stocks over several horizons.
-- (Equal-weighted on purpose: no market-cap feed is needed, and one mega-cap
-- cannot dominate its sector's number.)
CREATE OR REPLACE TABLE sector_performance AS
SELECT
    sector,
    COUNT(*)            AS n_stocks,
    AVG(ret_1d)         AS ret_1d,
    AVG(ret_1w)         AS ret_1w,
    AVG(ret_1m)         AS ret_1m,
    AVG(ret_3m)         AS ret_3m,
    AVG(ret_ytd)        AS ret_ytd,
    AVG(ret_1y)         AS ret_1y,
    AVG(vol_1y)         AS avg_vol_1y,
    AVG(CASE WHEN above_sma_200 THEN 1.0 ELSE 0.0 END) AS share_above_sma_200
FROM stock_snapshot
WHERE NOT is_benchmark
GROUP BY sector;
