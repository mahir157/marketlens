"""DuckDB connection, schema and small helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import duckdb

SCHEMA = """
CREATE TABLE IF NOT EXISTS dim_ticker (
    ticker       VARCHAR PRIMARY KEY,
    name         VARCHAR,
    sector       VARCHAR,
    is_benchmark BOOLEAN
);

-- One row per ticker per trading day, exactly as delivered by the source.
-- `close` is split-adjusted; `adj_close` is also dividend-adjusted.
CREATE TABLE IF NOT EXISTS raw_prices (
    ticker    VARCHAR NOT NULL,
    date      DATE    NOT NULL,
    open      DOUBLE,
    high      DOUBLE,
    low       DOUBLE,
    close     DOUBLE,
    adj_close DOUBLE,
    volume    BIGINT,
    loaded_at TIMESTAMP,
    PRIMARY KEY (ticker, date)
);

CREATE TABLE IF NOT EXISTS load_log (
    run_id       VARCHAR,
    run_at       TIMESTAMP,
    ticker       VARCHAR,
    action       VARCHAR,     -- new | incremental | up_to_date | full_refresh | failed
    rows_written INTEGER,
    detail       VARCHAR
);

CREATE TABLE IF NOT EXISTS dq_results (
    run_id     VARCHAR,
    run_at     TIMESTAMP,
    layer      VARCHAR,       -- raw | derived
    check_name VARCHAR,
    severity   VARCHAR,       -- error (blocks publishing) | warn
    status     VARCHAR,       -- PASS | WARN | FAIL
    value      VARCHAR,
    detail     VARCHAR
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id         VARCHAR PRIMARY KEY,
    started_at     TIMESTAMP,
    finished_at    TIMESTAMP,
    status         VARCHAR,   -- ok | failed
    source         VARCHAR,   -- yfinance | demo
    data_through   DATE,
    tickers_loaded INTEGER,
    rows_written   INTEGER,
    detail         VARCHAR
);

CREATE TABLE IF NOT EXISTS meta (
    key   VARCHAR PRIMARY KEY,
    value VARCHAR
);
"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def connect(path: str | Path, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    path = Path(path)
    if not read_only:
        path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path), read_only=read_only)


def init_schema(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(SCHEMA)


def sync_universe(con: duckdb.DuckDBPyConnection, universe) -> None:
    """Make dim_ticker match the configured universe."""
    con.execute("DELETE FROM dim_ticker")
    con.executemany("INSERT INTO dim_ticker VALUES (?, ?, ?, ?)", [list(r) for r in universe])


def set_meta(con: duckdb.DuckDBPyConnection, **items: str) -> None:
    for key, value in items.items():
        con.execute("DELETE FROM meta WHERE key = ?", [key])
        con.execute("INSERT INTO meta VALUES (?, ?)", [key, str(value)])


def get_meta(con: duckdb.DuckDBPyConnection) -> dict[str, str]:
    return dict(con.execute("SELECT key, value FROM meta").fetchall())
