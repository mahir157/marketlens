"""Incremental extract-and-load into DuckDB.

Strategy
--------
* A ticker with no stored rows gets its full history (`history_years`).
* Otherwise only the most recent days are fetched: from `last_date - OVERLAP_DAYS`.
* The overlap is the integrity check. Yahoo restates `adj_close` for *all*
  earlier days whenever a split or dividend happens. If the overlapping days
  we just fetched disagree with what we stored (beyond ADJ_TOLERANCE), our
  stored history is stale, so that ticker is dropped and re-downloaded in full.
* A ticker that returns nothing keeps its existing rows and is logged as failed.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

import duckdb
import pandas as pd

from .config import ADJ_TOLERANCE, HISTORY_YEARS, OVERLAP_DAYS
from .db import utcnow
from .sources import PriceSource
from .universe import UNIVERSE, all_tickers

log = logging.getLogger(__name__)


@dataclass
class LoadResult:
    new: list[str] = field(default_factory=list)
    incremental: list[str] = field(default_factory=list)
    up_to_date: list[str] = field(default_factory=list)
    full_refresh: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    rows_written: int = 0
    events: list[tuple] = field(default_factory=list)   # (ticker, action, rows, detail)

    def record(self, ticker: str, action: str, rows: int = 0, detail: str = "") -> None:
        getattr(self, action).append(ticker)
        self.rows_written += rows
        self.events.append((ticker, action, rows, detail))

    def summary(self) -> str:
        return (f"new={len(self.new)} incremental={len(self.incremental)} "
                f"up_to_date={len(self.up_to_date)} full_refresh={len(self.full_refresh)} "
                f"failed={len(self.failed)} rows_written={self.rows_written}")


def _stored_last_dates(con: duckdb.DuckDBPyConnection) -> dict[str, date]:
    return dict(con.execute("SELECT ticker, MAX(date) FROM raw_prices GROUP BY ticker").fetchall())


def adjustment_drift(con: duckdb.DuckDBPyConnection, ticker: str, fresh: pd.DataFrame,
                     last_date: date) -> tuple[float, date | None]:
    """Largest relative gap between freshly fetched and stored adj_close.

    Only days strictly before `last_date` are compared: the last stored day may
    have been written mid-session and legitimately changes.
    """
    stored = con.execute(
        "SELECT date, adj_close FROM raw_prices WHERE ticker = ? AND date < ?",
        [ticker, last_date]).df()
    if stored.empty or fresh.empty:
        return 0.0, None
    stored["date"] = pd.to_datetime(stored["date"])
    merged = fresh.assign(date=pd.to_datetime(fresh["date"])).merge(
        stored, on="date", suffixes=("_new", "_old"))
    if merged.empty:
        return 0.0, None
    rel = (merged["adj_close_new"] / merged["adj_close_old"] - 1).abs()
    worst = rel.idxmax()
    return float(rel[worst]), merged.loc[worst, "date"].date()


def _write(con: duckdb.DuckDBPyConnection, ticker: str, frame: pd.DataFrame,
           replace_from: date | None) -> int:
    """Replace stored rows (all of them, or those on/after `replace_from`) in one transaction."""
    stage = frame.copy()
    stage["date"] = pd.to_datetime(stage["date"])
    if replace_from is not None:
        stage = stage[stage["date"] >= pd.Timestamp(replace_from)]
    con.register("_stage", stage)
    try:
        con.execute("BEGIN")
        if replace_from is None:
            con.execute("DELETE FROM raw_prices WHERE ticker = ?", [ticker])
        else:
            con.execute("DELETE FROM raw_prices WHERE ticker = ? AND date >= ?", [ticker, replace_from])
        con.execute(
            """INSERT INTO raw_prices
               SELECT ticker, CAST(date AS DATE), open, high, low, close, adj_close,
                      CAST(volume AS BIGINT), ?
               FROM _stage""", [utcnow()])
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    finally:
        con.unregister("_stage")
    return len(stage)


def _by_ticker(frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {t: g.sort_values("date").reset_index(drop=True) for t, g in frame.groupby("ticker")}


def load_prices(con: duckdb.DuckDBPyConnection, source: PriceSource, universe=UNIVERSE, *,
                today: date, history_years: int = HISTORY_YEARS,
                full_refresh: bool = False) -> LoadResult:
    result = LoadResult()
    tickers = all_tickers(universe)
    start_full = today - timedelta(days=int(365.25 * history_years))
    last = _stored_last_dates(con)

    # 1. Tickers that need their whole history.
    need_full = [t for t in tickers if full_refresh or t not in last]
    first_load = {t: (t not in last) for t in need_full}

    # 2. Everyone else: group by start date so each group is one fetch.
    groups: dict[date, list[str]] = defaultdict(list)
    for t in tickers:
        if t not in need_full:
            groups[last[t] - timedelta(days=OVERLAP_DAYS)].append(t)

    def full_load(batch: list[str], action_if_missing: dict[str, str] | None = None,
                  detail: dict[str, str] | None = None) -> None:
        if not batch:
            return
        fetched = _by_ticker(source.fetch(batch, start_full, today))
        for t in batch:
            frame = fetched.get(t)
            if frame is None or frame.empty:
                result.record(t, "failed", 0, "no data returned by source")
                continue
            rows = _write(con, t, frame, replace_from=None)
            action = "new" if first_load.get(t, False) else "full_refresh"
            result.record(t, action, rows, (detail or {}).get(t, ""))

    full_load(need_full)

    # 3. Incremental groups, with the adjustment check.
    stale: dict[str, str] = {}
    for start, batch in sorted(groups.items()):
        fetched = _by_ticker(source.fetch(batch, start, today))
        for t in batch:
            frame = fetched.get(t)
            if frame is None or frame.empty:
                result.record(t, "failed", 0, "no data returned by source")
                continue
            drift, when = adjustment_drift(con, t, frame, last[t])
            if drift > ADJ_TOLERANCE:
                stale[t] = (f"adj_close for {when} moved {drift:.2%} vs stored "
                            f"(split or dividend restated history)")
                continue
            rows = _write(con, t, frame, replace_from=last[t])
            new_days = int((pd.to_datetime(frame["date"]) > pd.Timestamp(last[t])).sum())
            result.record(t, "incremental" if new_days else "up_to_date", rows,
                          f"{new_days} new day(s)")

    # 4. Re-download anything whose stored history went stale.
    if stale:
        log.info("Full refresh for %d ticker(s): %s", len(stale), ", ".join(stale))
        first_load.update({t: False for t in stale})
        full_load(list(stale), detail=stale)

    return result


def log_load(con: duckdb.DuckDBPyConnection, run_id: str, result: LoadResult) -> None:
    now = utcnow()
    con.executemany(
        "INSERT INTO load_log VALUES (?, ?, ?, ?, ?, ?)",
        [[run_id, now, t, action, rows, detail] for t, action, rows, detail in result.events])
