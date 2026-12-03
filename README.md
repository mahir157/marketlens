# MarketLens

An end-to-end market analytics project: a **daily ETL pipeline** that loads 100 large-cap US stocks (plus the S&P 500 benchmark) into a **SQL database**, runs **data-quality checks** before anything is published, and serves the results in an **interactive Streamlit dashboard**.

**[Live dashboard → marketlens-mahir.streamlit.app](https://marketlens-mahir.streamlit.app)** (refreshes every weekday after the US close)

![Market overview](docs/img/overview.png)

*Screenshots use the built-in synthetic demo data; the live pipeline loads real prices from Yahoo Finance.*

<details>
<summary>More screenshots: stock deep-dive, screener, pipeline health</summary>

![Stock deep-dive](docs/img/deep-dive.png)
![Screener](docs/img/screener.png)
![Pipeline](docs/img/pipeline.png)

</details>

## What it does

| | |
|---|---|
| **Data** | 100 large-cap US stocks across all 11 sectors + SPY as the benchmark, 5 years of daily history |
| **Pipeline** | `yfinance` → DuckDB → SQL transforms → Python indicators → quality gate → published database |
| **Analytics (SQL)** | daily returns, 20/50/200-day moving averages, rolling volatility, drawdown, 252-day beta vs SPY, 52-week high/low, sector performance, market breadth, monthly returns |
| **Indicators (Python)** | RSI (Wilder), MACD (12/26/9), Bollinger Bands (20, 2σ) |
| **Dashboard** | 4 pages: market overview, stock deep-dive, screener (with CSV export), pipeline health |
| **Automation** | GitHub Actions refreshes the data every weekday after the US market closes |
| **Quality** | 55 automated tests; 19 data-quality checks that block publishing when data looks wrong |

## Architecture

```mermaid
flowchart LR
    Y[Yahoo Finance] --> L[Incremental load<br/>new days only]
    L --> R[(DuckDB<br/>raw_prices)]
    R --> S[SQL transforms<br/>returns, averages, vol,<br/>drawdown, beta, breadth]
    R --> P[Python indicators<br/>RSI, MACD, Bollinger]
    S --> G{Data-quality<br/>gate}
    P --> G
    G -- pass --> U[Publish to<br/>GitHub Release]
    G -- fail --> X[Stop: previous good<br/>data stays live]
    U --> D[Streamlit dashboard]
```

## Engineering decisions worth a look

- **Incremental loads, with split/dividend detection.** After the first load, only new days are fetched. Yahoo restates *every* past adjusted price when a stock splits or pays a dividend, so each run also re-fetches a 7-day overlap and compares it with what is stored. If a stored `adj_close` has drifted, that ticker's full history is re-downloaded instead of appended. This is covered by tests that simulate a 2-for-1 split and a dividend.
- **A quality gate that can stop the pipeline.** Checks cover coverage, freshness, missing or non-positive prices, inconsistent OHLC bars, extreme daily moves (an unadjusted split looks like a -50% day), row-count reconciliation between layers, RSI and Bollinger sanity, and more. Any *blocking* failure makes the run exit non-zero, so the workflow never publishes bad data and the dashboard keeps serving the last good build.
- **SQL where SQL is the right tool, Python where it isn't.** Window-function analytics (rolling beta, drawdown, breadth) live in versioned `.sql` files and are verified against independent pandas/numpy calculations in the tests. Recursive indicators (RSI, MACD) are computed in Python.
- **Rolling statistics are `NULL` until their window is full**, so a short history never produces a misleadingly "complete" number.
- **Runs offline.** `--demo` generates deterministic, realistic synthetic prices (market and sector factors, volatility clustering, earnings-style jumps). Because the generator is prefix-stable, incremental loading can be tested without a network. The dashboard falls back to demo data automatically if no database is available and says so on screen.
- **No database in git.** The pipeline publishes the DuckDB file as a GitHub Release asset; the dashboard downloads it. The same file seeds the next day's incremental run.

## Run it locally

```bash
git clone https://github.com/mahir157/marketlens.git
cd marketlens
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt

python -m marketlens run --demo      # offline, takes a few seconds
streamlit run streamlit_app.py
```

With live data (needs internet; the first run downloads ~5 years for 101 tickers):

```bash
python -m marketlens run
python -m marketlens status
```

`python -m marketlens run` exits `0` when the data is safe to publish, `1` when a data-quality check fails, and `2` if the run crashes. Useful flags: `--small` (22 tickers), `--full-refresh`, `--db PATH`, `--years N`.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

Tests cover the indicators, SQL transforms (checked against pandas/numpy), incremental loading and split detection, every data-quality check, the pipeline's exit codes, the Yahoo response parser, and a render test for every dashboard page. CI runs them on every push.

## Deploy

1. Push to GitHub and enable Actions (Settings → Actions → General → *Read and write permissions*).
2. Run the **Daily data refresh** workflow once from the Actions tab. It creates the `data-latest` release.
3. Deploy `streamlit_app.py` on [Streamlit Community Cloud](https://share.streamlit.io). The repository must be public so the app can download the release.

## Project layout

```
marketlens/        pipeline package
  sources.py       Yahoo Finance source + offline demo source
  load.py          incremental loader and split/dividend detection
  sql/             numbered SQL transforms
  indicators.py    RSI, MACD, Bollinger Bands
  metrics.py       Sharpe, Sortino, VaR, beta, drawdown
  quality.py       data-quality gate
  pipeline.py      orchestration and CLI
dashboard/         Streamlit pages and shared helpers
tests/             pytest suite
.github/workflows/ CI and the daily refresh
```

## Notes and limitations

- Data is **end-of-day**, refreshed once per weekday, not real-time.
- Yahoo Finance is an unofficial, free source with no uptime guarantee. The pipeline retries, validates what it receives, and refuses to publish suspect data, but it should not be used for trading.
- Sector performance is equal-weighted across the sector's stocks (no market-cap data is used).
- GitHub disables scheduled workflows after 60 days without repository activity; re-enable it from the Actions tab if that happens.
- For education and portfolio purposes only. **Not investment advice.**
