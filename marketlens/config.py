"""Central configuration. Everything tunable lives here."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = Path(__file__).resolve().parent / "sql"

BENCHMARK = "SPY"
HISTORY_YEARS = 5            # depth of the first load for each ticker
TRADING_DAYS = 252
RISK_FREE_RATE = 0.04        # annual, used for Sharpe / Sortino / alpha

# Incremental loading
OVERLAP_DAYS = 7             # calendar days re-fetched on every incremental load
ADJ_TOLERANCE = 2e-4         # relative change in a stored adj_close that signals a split/dividend

# Data-quality thresholds
MIN_ROWS_PER_TICKER = 250
MIN_COVERAGE = 0.95          # share of the universe that must have data
MAX_STALE_DAYS = 5           # calendar days between the latest bar and "today"
EXTREME_RETURN_ERROR = 0.45  # |daily return| at or above this blocks publishing
EXTREME_RETURN_WARN = 0.25

DEFAULT_DATA_URL = (
    "https://github.com/mahir157/marketlens/releases/download/data-latest/marketlens.duckdb"
)


def db_path() -> Path:
    """Database location. Override with MARKETLENS_DB."""
    return Path(os.environ.get("MARKETLENS_DB", ROOT / "data" / "marketlens.duckdb"))


def data_url() -> str:
    """Where the dashboard downloads the published database from."""
    return os.environ.get("MARKETLENS_DATA_URL", DEFAULT_DATA_URL)
