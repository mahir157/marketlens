"""Transform raw prices into analytics tables.

Stage 1 (SQL):    prices_adj -> daily_returns -> price_features -> rolling_beta
Stage 2 (Python): indicators (RSI, MACD, Bollinger Bands)
Stage 3 (SQL):    stock_snapshot, sector_performance, market_breadth, monthly_returns

Every table is rebuilt from `raw_prices` on each run (CREATE OR REPLACE), so the
derived layer is always consistent with the raw layer and cheap to reason about.
"""

from __future__ import annotations

import logging

import duckdb

from .config import BENCHMARK, SQL_DIR
from .indicators import compute_all

log = logging.getLogger(__name__)

STAGE_1 = ["01_prices_adj.sql", "02_returns.sql", "03_features.sql", "04_beta.sql"]
STAGE_3 = ["05_snapshot.sql", "06_sector_performance.sql", "07_market_breadth.sql", "08_monthly_returns.sql"]

DERIVED_TABLES = ["prices_adj", "daily_returns", "price_features", "rolling_beta", "indicators",
                  "stock_snapshot", "sector_performance", "market_breadth", "monthly_returns"]


def run_sql_file(con: duckdb.DuckDBPyConnection, name: str) -> None:
    sql = (SQL_DIR / name).read_text().replace("{benchmark}", BENCHMARK)
    con.execute(sql)


def build_indicators(con: duckdb.DuckDBPyConnection) -> int:
    prices = con.execute("SELECT ticker, date, close FROM prices_adj ORDER BY ticker, date").df()
    ind = compute_all(prices)
    con.register("_ind", ind)
    try:
        con.execute("CREATE OR REPLACE TABLE indicators AS SELECT * FROM _ind")
    finally:
        con.unregister("_ind")
    return len(ind)


def run_transform(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Rebuild every derived table. Returns row counts per table."""
    for name in STAGE_1:
        run_sql_file(con, name)
    build_indicators(con)
    for name in STAGE_3:
        run_sql_file(con, name)
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in DERIVED_TABLES}
    log.info("Transform complete: %s", counts)
    return counts
