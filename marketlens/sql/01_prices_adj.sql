-- Adjusted prices.
-- Yahoo's `close` is split-adjusted; `adj_close` is split- AND dividend-adjusted.
-- Scaling open/high/low by adj_close / close puts the whole bar on the adjusted
-- basis, so candlesticks, returns and moving averages all agree with each other.
CREATE OR REPLACE TABLE prices_adj AS
SELECT
    ticker,
    date,
    open  * adj_close / close AS open,
    high  * adj_close / close AS high,
    low   * adj_close / close AS low,
    adj_close                 AS close,
    volume
FROM raw_prices
WHERE close > 0 AND adj_close > 0;
