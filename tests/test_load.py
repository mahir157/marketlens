from datetime import timedelta

import pandas as pd
import pytest

from marketlens import db
from marketlens.load import load_prices
from marketlens.sources import DemoSource, last_business_day
from marketlens.universe import all_tickers

from .helpers import EmptySource, RestatedSource
from .conftest import TODAY


def _count(con):
    return con.execute("SELECT COUNT(*) FROM raw_prices").fetchone()[0]


def test_first_load_is_full_history(con, universe, demo):
    r = load_prices(con, demo, universe, today=TODAY, history_years=3)
    assert sorted(r.new) == sorted(all_tickers(universe))
    assert not r.failed and r.rows_written == _count(con)
    first = con.execute("SELECT MIN(date) FROM raw_prices").fetchone()[0]
    assert (TODAY - first).days >= 3 * 365 - 10


def test_rerun_same_day_writes_nothing_new(con, universe, demo):
    load_prices(con, demo, universe, today=TODAY, history_years=2)
    before = _count(con)
    r = load_prices(con, demo, universe, today=TODAY, history_years=2)
    assert len(r.up_to_date) == len(all_tickers(universe))
    assert _count(con) == before


def test_incremental_appends_only_new_days_and_matches_full_load(universe):
    earlier = TODAY - timedelta(days=10)
    earlier = last_business_day(earlier)

    inc = db.connect(":memory:"); db.init_schema(inc)
    load_prices(inc, DemoSource(universe, today=earlier), universe, today=earlier, history_years=2)
    n_before = _count(inc)
    r = load_prices(inc, DemoSource(universe, today=TODAY), universe, today=TODAY, history_years=2)
    assert len(r.incremental) == len(all_tickers(universe))
    assert not r.full_refresh                      # nothing restated -> no re-download
    assert r.rows_written < 0.2 * n_before         # a handful of days, not a reload

    full = db.connect(":memory:"); db.init_schema(full)
    load_prices(full, DemoSource(universe, today=TODAY), universe, today=TODAY, history_years=2)
    a = inc.execute("SELECT ticker, date, adj_close FROM raw_prices ORDER BY 1, 2").df()
    # the two databases start on different days; compare where they overlap
    b = full.execute("SELECT ticker, date, adj_close FROM raw_prices ORDER BY 1, 2").df()
    merged = a.merge(b, on=["ticker", "date"])
    assert len(merged) > 0.9 * len(b)
    assert a['date'].max() == b['date'].max()
    assert (merged["adj_close_x"] - merged["adj_close_y"]).abs().max() < 1e-9
    dupes = inc.execute("SELECT COUNT(*) FROM (SELECT ticker, date FROM raw_prices GROUP BY 1,2 HAVING COUNT(*)>1)").fetchone()[0]
    assert dupes == 0


@pytest.mark.parametrize("mode,factor", [("split", 0.5), ("dividend", 0.985)])
def test_split_or_dividend_triggers_full_refresh_of_that_ticker_only(universe, mode, factor):
    earlier = last_business_day(TODAY - timedelta(days=10))
    con = db.connect(":memory:"); db.init_schema(con)
    load_prices(con, DemoSource(universe, today=earlier), universe, today=earlier, history_years=2)
    old_hist = con.execute("SELECT date, adj_close FROM raw_prices WHERE ticker='AAPL' ORDER BY date").df()

    src = RestatedSource(DemoSource(universe, today=TODAY), "AAPL", effective=earlier + timedelta(days=1),
                         factor=factor, mode=mode)
    r = load_prices(con, src, universe, today=TODAY, history_years=2)

    assert r.full_refresh == ["AAPL"]
    assert "AAPL" not in r.incremental
    assert len(r.incremental) == len(all_tickers(universe)) - 1
    new_hist = con.execute("SELECT date, adj_close FROM raw_prices WHERE ticker='AAPL' ORDER BY date").df()
    m = old_hist.merge(new_hist, on="date")
    assert (m["adj_close_y"] / m["adj_close_x"] - factor).abs().max() < 1e-9   # whole history restated


def test_tiny_float_noise_is_not_treated_as_a_split(universe):
    earlier = last_business_day(TODAY - timedelta(days=10))
    con = db.connect(":memory:"); db.init_schema(con)
    load_prices(con, DemoSource(universe, today=earlier), universe, today=earlier, history_years=2)
    src = RestatedSource(DemoSource(universe, today=TODAY), "AAPL", earlier + timedelta(days=1),
                         factor=1 + 5e-5, mode="dividend")
    r = load_prices(con, src, universe, today=TODAY, history_years=2)
    assert not r.full_refresh


def test_empty_source_keeps_existing_data_and_flags_failures(con, universe, demo):
    load_prices(con, demo, universe, today=TODAY, history_years=2)
    before = _count(con)
    r = load_prices(con, EmptySource(), universe, today=TODAY, history_years=2)
    assert sorted(r.failed) == sorted(all_tickers(universe))
    assert _count(con) == before


def test_full_refresh_flag_redownloads_everything(con, universe, demo):
    load_prices(con, demo, universe, today=TODAY, history_years=2)
    r = load_prices(con, demo, universe, today=TODAY, history_years=2, full_refresh=True)
    assert sorted(r.full_refresh) == sorted(all_tickers(universe)) and not r.new
