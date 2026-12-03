"""Data-quality gate.

Each check is either severity "error" (a failure blocks publishing: the CLI
exits non-zero and the workflow never uploads the database) or "warn" (shown on
the dashboard, doesn't block). Results are stored in `dq_results` so the
dashboard's Pipeline page can show them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import duckdb

from .config import (BENCHMARK, EXTREME_RETURN_ERROR, EXTREME_RETURN_WARN, MAX_STALE_DAYS,
                     MIN_COVERAGE, MIN_ROWS_PER_TICKER)
from .db import utcnow
from .universe import UNIVERSE, all_tickers


@dataclass
class CheckResult:
    layer: str          # raw | derived
    name: str
    severity: str       # error | warn
    status: str         # PASS | WARN | FAIL
    value: str = ""
    detail: str = ""


@dataclass
class QualityReport:
    results: list[CheckResult] = field(default_factory=list)

    def add(self, layer: str, name: str, severity: str, ok: bool, value="", detail: str = "") -> None:
        status = "PASS" if ok else ("FAIL" if severity == "error" else "WARN")
        self.results.append(CheckResult(layer, name, severity, status, str(value), detail))

    @property
    def failures(self) -> list[CheckResult]:
        return [r for r in self.results if r.status == "FAIL"]

    @property
    def warnings(self) -> list[CheckResult]:
        return [r for r in self.results if r.status == "WARN"]

    @property
    def passed(self) -> bool:
        return not self.failures

    def summary(self) -> str:
        n = len(self.results)
        return (f"{n - len(self.failures) - len(self.warnings)}/{n} passed, "
                f"{len(self.warnings)} warning(s), {len(self.failures)} failure(s)")

    def persist(self, con: duckdb.DuckDBPyConnection, run_id: str) -> None:
        now = utcnow()
        con.executemany(
            "INSERT INTO dq_results VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [[run_id, now, r.layer, r.name, r.severity, r.status, r.value, r.detail]
             for r in self.results])


def _q(con, sql: str, params=None):
    return con.execute(sql, params or []).fetchone()[0]


def _names(rows, limit: int = 6) -> str:
    items = [str(r[0]) for r in rows]
    more = f" (+{len(items) - limit} more)" if len(items) > limit else ""
    return ", ".join(items[:limit]) + more


def check_raw(con: duckdb.DuckDBPyConnection, report: QualityReport, *, today: date,
              universe=UNIVERSE) -> None:
    expected = all_tickers(universe)
    n_expected = len(expected)

    # --- completeness -----------------------------------------------------
    rows = con.execute(
        "SELECT ticker, COUNT(*) FROM raw_prices GROUP BY ticker").fetchall()
    have = {t: n for t, n in rows}
    deep = [t for t in expected if have.get(t, 0) >= MIN_ROWS_PER_TICKER]
    coverage = len(deep) / n_expected if n_expected else 0
    missing = [t for t in expected if t not in deep]
    report.add("raw", "universe_coverage", "error", coverage >= MIN_COVERAGE,
               f"{coverage:.1%}",
               f"{len(deep)}/{n_expected} tickers have >= {MIN_ROWS_PER_TICKER} rows"
               + (f"; short or missing: {', '.join(missing[:8])}" if missing else ""))

    report.add("raw", "benchmark_present", "error", have.get(BENCHMARK, 0) >= MIN_ROWS_PER_TICKER,
               have.get(BENCHMARK, 0), f"{BENCHMARK} is required for beta and relative performance")

    # --- freshness --------------------------------------------------------
    latest = _q(con, "SELECT MAX(date) FROM raw_prices")
    if latest is None:
        report.add("raw", "data_freshness", "error", False, "no data", "raw_prices is empty")
    else:
        age = (today - latest).days
        report.add("raw", "data_freshness", "error", age <= MAX_STALE_DAYS, f"{age} day(s) old",
                   f"latest bar is {latest}; limit is {MAX_STALE_DAYS} calendar days")
        lag = con.execute(
            "SELECT ticker FROM raw_prices GROUP BY ticker HAVING MAX(date) < ? - INTERVAL 5 DAY ORDER BY ticker",
            [latest]).fetchall()
        report.add("raw", "tickers_up_to_date", "warn", not lag, len(lag),
                   "all tickers reach the latest date" if not lag else f"behind: {_names(lag)}")

    # --- validity ---------------------------------------------------------
    bad = _q(con, """SELECT COUNT(*) FROM raw_prices
                     WHERE close IS NULL OR adj_close IS NULL OR open IS NULL OR high IS NULL OR low IS NULL
                        OR close <= 0 OR adj_close <= 0 OR open <= 0 OR high <= 0 OR low <= 0""")
    report.add("raw", "no_missing_or_nonpositive_prices", "error", bad == 0, bad,
               "every OHLC and adj_close value is present and > 0")

    total = max(_q(con, "SELECT COUNT(*) FROM raw_prices"), 1)
    ohlc = _q(con, """SELECT COUNT(*) FROM raw_prices
                      WHERE high < GREATEST(open, close, low) * 0.9999
                         OR low  > LEAST(open, close, high)  * 1.0001""")
    report.add("raw", "ohlc_consistent", "error" if ohlc / total > 0.005 else "warn", ohlc == 0, ohlc,
               "high >= open/close/low and low <= open/close/high"
               + ("" if ohlc == 0 else f" ({ohlc / total:.2%} of rows violate)"))

    zero_vol = _q(con, "SELECT COUNT(*) FROM raw_prices WHERE volume IS NULL OR volume <= 0")
    report.add("raw", "volume_present", "warn", zero_vol / total < 0.001, zero_vol,
               "share of rows with zero or missing volume is below 0.1%")

    gaps = con.execute("""
        SELECT ticker FROM (
            SELECT ticker, date - LAG(date) OVER (PARTITION BY ticker ORDER BY date) AS gap FROM raw_prices)
        WHERE gap > 5 GROUP BY ticker ORDER BY ticker""").fetchall()
    report.add("raw", "no_date_gaps", "warn", not gaps, len(gaps),
               "no ticker is missing more than 5 consecutive calendar days"
               if not gaps else f"gaps in: {_names(gaps)}")


def check_derived(con: duckdb.DuckDBPyConnection, report: QualityReport, *, universe=UNIVERSE) -> None:
    n_expected = len(all_tickers(universe))

    # --- extreme returns (usually an unadjusted split or a bad tick) --------
    extreme_err = con.execute(
        "SELECT ticker, date, ret FROM daily_returns WHERE ABS(ret) >= ? ORDER BY ABS(ret) DESC",
        [EXTREME_RETURN_ERROR]).fetchall()
    report.add("derived", "no_extreme_daily_returns", "error", not extreme_err, len(extreme_err),
               f"|daily return| below {EXTREME_RETURN_ERROR:.0%}"
               if not extreme_err else "; ".join(f"{t} {d} {r:+.0%}" for t, d, r in extreme_err[:4]))
    extreme_warn = con.execute(
        "SELECT ticker, date, ret FROM daily_returns WHERE ABS(ret) >= ? AND ABS(ret) < ? ORDER BY ABS(ret) DESC",
        [EXTREME_RETURN_WARN, EXTREME_RETURN_ERROR]).fetchall()
    report.add("derived", "large_daily_moves", "warn", not extreme_warn, len(extreme_warn),
               f"no moves of {EXTREME_RETURN_WARN:.0%}+ (large moves can be genuine, e.g. earnings)"
               if not extreme_warn else "; ".join(f"{t} {d} {r:+.0%}" for t, d, r in extreme_warn[:4]))

    # --- layers agree -----------------------------------------------------
    n_raw = _q(con, "SELECT COUNT(*) FROM raw_prices")
    n_adj = _q(con, "SELECT COUNT(*) FROM prices_adj")
    n_feat = _q(con, "SELECT COUNT(*) FROM price_features")
    report.add("derived", "row_counts_reconcile", "error", n_raw == n_adj == n_feat,
               f"{n_raw:,}", f"raw_prices, prices_adj and price_features all have {n_raw:,} rows" if n_raw == n_adj == n_feat else f"raw {n_raw:,} / adjusted {n_adj:,} / features {n_feat:,}")

    n_snap = _q(con, "SELECT COUNT(*) FROM stock_snapshot")
    report.add("derived", "snapshot_covers_universe", "error", n_snap / n_expected >= MIN_COVERAGE,
               f"{n_snap}/{n_expected}", "stock_snapshot has one row per loaded ticker")

    n_asof = _q(con, "SELECT COUNT(DISTINCT as_of) FROM stock_snapshot")
    report.add("derived", "snapshot_single_date", "warn", n_asof == 1, n_asof,
               "every ticker's snapshot is as of the same date")

    n_sec = _q(con, "SELECT COUNT(*) FROM sector_performance")
    report.add("derived", "all_sectors_present", "error", n_sec == 11, n_sec, "11 GICS sectors in sector_performance")

    # --- indicator and metric sanity -----------------------------------------
    rsi_bad = _q(con, "SELECT COUNT(*) FROM indicators WHERE rsi14 < 0 OR rsi14 > 100")
    report.add("derived", "rsi_in_range", "error", rsi_bad == 0, rsi_bad, "RSI always between 0 and 100")

    bb_bad = _q(con, "SELECT COUNT(*) FROM indicators WHERE bb_upper < bb_mid OR bb_mid < bb_lower")
    report.add("derived", "bollinger_ordered", "error", bb_bad == 0, bb_bad, "lower band <= middle band <= upper band")

    beta_bad = con.execute(
        "SELECT ticker FROM stock_snapshot WHERE NOT is_benchmark AND (beta_1y < -1 OR beta_1y > 4)").fetchall()
    report.add("derived", "beta_plausible", "warn", not beta_bad, len(beta_bad),
               "betas are between -1 and 4" if not beta_bad else f"check: {_names(beta_bad)}")

    spy_beta = con.execute("SELECT beta_1y FROM stock_snapshot WHERE ticker = ?", [BENCHMARK]).fetchone()
    ok = spy_beta is not None and spy_beta[0] is not None and abs(spy_beta[0] - 1) < 1e-6
    report.add("derived", "benchmark_beta_is_one", "error", ok, "n/a" if not spy_beta else f"{spy_beta[0]}",
               f"{BENCHMARK}'s beta against itself must be exactly 1")

    breadth_bad = _q(con, "SELECT COUNT(*) FROM market_breadth WHERE advancers + decliners > n_stocks")
    report.add("derived", "breadth_consistent", "error", breadth_bad == 0, breadth_bad,
               "advancers + decliners never exceed the number of stocks")


def run_quality_checks(con: duckdb.DuckDBPyConnection, *, today: date, universe=UNIVERSE) -> QualityReport:
    report = QualityReport()
    check_raw(con, report, today=today, universe=universe)
    check_derived(con, report, universe=universe)
    return report
