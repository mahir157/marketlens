from datetime import date

import numpy as np
import pandas as pd
import pytest

from marketlens.sources import DemoSource, PRICE_COLUMNS, parse_yfinance_frame
from marketlens.universe import all_tickers, small_universe

FIELDS = ["Open", "High", "Low", "Close", "Adj Close", "Volume"]


def _raw(order):
    idx = pd.bdate_range("2026-11-02", periods=4, name="Date")
    cols = pd.MultiIndex.from_product([["AAA", "BBB"], FIELDS] if order == "ticker_first" else [FIELDS, ["AAA", "BBB"]])
    df = pd.DataFrame(np.arange(len(idx) * len(cols), dtype=float).reshape(len(idx), len(cols)) + 10, index=idx, columns=cols)
    return df


@pytest.mark.parametrize("order", ["ticker_first", "field_first"])
def test_parse_handles_both_multiindex_layouts(order):
    out = parse_yfinance_frame(_raw(order), ["AAA", "BBB"])
    assert list(out.columns) == PRICE_COLUMNS
    assert set(out["ticker"]) == {"AAA", "BBB"} and len(out) == 8


def test_parse_single_ticker_flat_frame_and_empty_inputs():
    flat = _raw("ticker_first")["AAA"]
    out = parse_yfinance_frame(flat, ["AAA"])
    assert len(out) == 4 and (out["ticker"] == "AAA").all()
    assert parse_yfinance_frame(None, ["AAA"]).empty
    assert parse_yfinance_frame(pd.DataFrame(), ["AAA"]).empty


def test_parse_drops_rows_without_a_price():
    raw = _raw("ticker_first")
    raw[("AAA", "Close")] = np.nan
    raw[("AAA", "Adj Close")] = np.nan
    out = parse_yfinance_frame(raw, ["AAA", "BBB"])
    assert set(out["ticker"]) == {"BBB"}


def test_demo_source_is_deterministic_and_prefix_stable():
    u = small_universe(1)
    a = DemoSource(u, today=date(2026, 12, 3)).fetch(["AAPL"], date(2024, 1, 1), date(2026, 12, 3))
    b = DemoSource(u, today=date(2026, 12, 3)).fetch(["AAPL"], date(2024, 1, 1), date(2026, 12, 3))
    pd.testing.assert_frame_equal(a, b)
    older = DemoSource(u, today=date(2026, 6, 1)).fetch(["AAPL"], date(2024, 1, 1), date(2026, 6, 1))
    merged = older.merge(a, on="date")
    assert len(merged) == len(older)
    assert np.allclose(merged["close_x"], merged["close_y"])      # history never changes when time moves on


def test_demo_prices_are_internally_valid():
    df = DemoSource(small_universe(2), today=date(2026, 12, 3)).fetch(all_tickers(small_universe(2)), date(2022, 1, 1), date(2026, 12, 3))
    assert (df[["open", "high", "low", "close"]] > 0).all().all()
    assert (df["high"] >= df[["open", "close"]].max(axis=1) - 1e-9).all()
    assert (df["low"] <= df[["open", "close"]].min(axis=1) + 1e-9).all()
    assert (df["volume"] > 0).all()
    assert df["date"].dt.dayofweek.lt(5).all()
