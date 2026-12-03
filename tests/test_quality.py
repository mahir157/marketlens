from datetime import timedelta

import pytest

from marketlens.load import load_prices
from marketlens.quality import run_quality_checks
from marketlens.transform import run_transform

from .conftest import TODAY


@pytest.fixture()
def built(con, universe, demo):
    load_prices(con, demo, universe, today=TODAY, history_years=3)
    run_transform(con)
    return con


def _status(report, name):
    return next(r for r in report.results if r.name == name).status


def test_clean_data_passes_every_check(built, universe):
    rep = run_quality_checks(built, today=TODAY, universe=universe)
    assert rep.passed and not rep.warnings, [r for r in rep.results if r.status != "PASS"]


def test_stale_data_fails(built, universe):
    rep = run_quality_checks(built, today=TODAY + timedelta(days=20), universe=universe)
    assert not rep.passed and _status(rep, "data_freshness") == "FAIL"


def test_missing_benchmark_fails(built, universe):
    built.execute("DELETE FROM raw_prices WHERE ticker = 'SPY'")
    run_transform(built)
    rep = run_quality_checks(built, today=TODAY, universe=universe)
    assert _status(rep, "benchmark_present") == "FAIL"


def test_low_coverage_fails(built, universe):
    built.execute("DELETE FROM raw_prices WHERE ticker IN (SELECT ticker FROM dim_ticker LIMIT 6)")
    run_transform(built)
    rep = run_quality_checks(built, today=TODAY, universe=universe)
    assert _status(rep, "universe_coverage") == "FAIL"


def test_unadjusted_split_is_caught_as_extreme_return(built, universe):
    # Half the history is at 2x the price -> a -50% "return" on the split day.
    built.execute("""UPDATE raw_prices SET open=open*2, high=high*2, low=low*2, close=close*2, adj_close=adj_close*2
                     WHERE ticker='AAPL' AND date < (SELECT MAX(date) - INTERVAL 100 DAY FROM raw_prices)""")
    run_transform(built)
    rep = run_quality_checks(built, today=TODAY, universe=universe)
    assert not rep.passed and _status(rep, "no_extreme_daily_returns") == "FAIL"


def test_nonpositive_and_null_prices_fail(built, universe):
    built.execute("UPDATE raw_prices SET close = NULL WHERE ticker='AAPL' AND date = (SELECT MAX(date) FROM raw_prices)")
    rep = run_quality_checks(built, today=TODAY, universe=universe)
    assert _status(rep, "no_missing_or_nonpositive_prices") == "FAIL"


def test_ohlc_violation_is_warning_when_rare(built, universe):
    built.execute("UPDATE raw_prices SET high = low * 0.9 WHERE ticker='AAPL' AND date = (SELECT MAX(date) FROM raw_prices)")
    rep = run_quality_checks(built, today=TODAY, universe=universe)
    assert _status(rep, "ohlc_consistent") == "WARN" and rep.passed


def test_results_persist(built, universe):
    rep = run_quality_checks(built, today=TODAY, universe=universe)
    rep.persist(built, "run1")
    n = built.execute("SELECT COUNT(*) FROM dq_results WHERE run_id='run1'").fetchone()[0]
    assert n == len(rep.results)
