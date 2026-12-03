"""The SQL layer is checked against independent pandas/numpy calculations."""
import numpy as np
import pandas as pd
import pytest

from marketlens.load import load_prices
from marketlens.transform import run_transform

from .conftest import TODAY


@pytest.fixture()
def built(con, universe, demo):
    load_prices(con, demo, universe, today=TODAY, history_years=3)
    run_transform(con)
    return con


def _px(con, ticker):
    return con.execute("SELECT date, close FROM prices_adj WHERE ticker = ? ORDER BY date", [ticker]).df().set_index("date")["close"]


def test_returns_match_pandas(built):
    px = _px(built, "AAPL")
    sql = built.execute("SELECT date, ret, log_ret FROM daily_returns WHERE ticker='AAPL' ORDER BY date").df().set_index("date")
    assert sql["ret"].iloc[1:].to_numpy() == pytest.approx(px.pct_change().iloc[1:].to_numpy())
    assert sql["log_ret"].iloc[1:].to_numpy() == pytest.approx(np.log(px).diff().iloc[1:].to_numpy())
    assert pd.isna(sql["ret"].iloc[0])


def test_moving_averages_vol_and_drawdown_match_pandas(built):
    px = _px(built, "JPM")
    f = built.execute("SELECT * FROM price_features WHERE ticker='JPM' ORDER BY date").df().set_index("date")
    for w in (20, 50, 200):
        exp = px.rolling(w).mean()
        assert f[f"sma_{w}"].dropna().to_numpy() == pytest.approx(exp.dropna().to_numpy())
        assert f[f"sma_{w}"].iloc[: w - 1].isna().all()          # NULL until the window is full
    vol = px.pct_change().rolling(30).std() * np.sqrt(252)
    assert f["vol_30d"].dropna().to_numpy() == pytest.approx(vol.dropna().to_numpy())
    dd = px / px.cummax() - 1
    assert f["drawdown"].to_numpy() == pytest.approx(dd.to_numpy())
    assert f["high_52w"].dropna().to_numpy() == pytest.approx(px.rolling(252).max().dropna().to_numpy())


def test_beta_matches_numpy(built):
    r = built.execute("""SELECT r.ret AS s, b.ret AS m FROM daily_returns r
                         JOIN daily_returns b ON b.ticker='SPY' AND b.date=r.date
                         WHERE r.ticker='XOM' AND r.ret IS NOT NULL ORDER BY r.date""").df().tail(252)
    expected = np.cov(r["s"], r["m"], ddof=1)[0, 1] / np.var(r["m"], ddof=1)
    got = built.execute("SELECT beta_1y FROM stock_snapshot WHERE ticker='XOM'").fetchone()[0]
    assert got == pytest.approx(expected)
    assert built.execute("SELECT beta_1y FROM stock_snapshot WHERE ticker='SPY'").fetchone()[0] == pytest.approx(1.0)


def test_snapshot_period_returns(built):
    px = _px(built, "MSFT")
    row = built.execute("SELECT * FROM stock_snapshot WHERE ticker='MSFT'").df().iloc[0]
    assert row["close"] == pytest.approx(px.iloc[-1])
    assert row["ret_1d"] == pytest.approx(px.iloc[-1] / px.iloc[-2] - 1)
    assert row["ret_1w"] == pytest.approx(px.iloc[-1] / px.iloc[-6] - 1)
    assert row["ret_1m"] == pytest.approx(px.iloc[-1] / px.iloc[-22] - 1)
    assert row["ret_1y"] == pytest.approx(px.iloc[-1] / px.iloc[-253] - 1)
    ytd_base = px[px.index < pd.Timestamp(px.index[-1].year, 1, 1)].iloc[-1]
    assert row["ret_ytd"] == pytest.approx(px.iloc[-1] / ytd_base - 1)
    yr = px.iloc[-252:]
    assert row["max_dd_1y"] == pytest.approx((yr / yr.cummax() - 1).min())
    assert row["pct_from_high_52w"] == pytest.approx(px.iloc[-1] / px.iloc[-252:].max() - 1)


def test_indicator_table_agrees_with_python_functions(built):
    from marketlens.indicators import rsi
    px = _px(built, "AAPL").reset_index(drop=True)
    got = built.execute("SELECT rsi14 FROM indicators WHERE ticker='AAPL' ORDER BY date").df()["rsi14"]
    assert got.dropna().to_numpy() == pytest.approx(rsi(px).dropna().to_numpy())


def test_sector_performance_is_equal_weighted_and_excludes_benchmark(built):
    sec = built.execute("SELECT * FROM sector_performance").df()
    assert len(sec) == 11 and sec["n_stocks"].eq(2).all()
    snap = built.execute("SELECT sector, ret_1d FROM stock_snapshot WHERE NOT is_benchmark").df()
    exp = snap.groupby("sector")["ret_1d"].mean()
    assert sec.set_index("sector")["ret_1d"].sort_index().to_numpy() == pytest.approx(exp.sort_index().to_numpy())


def test_market_breadth_counts(built):
    b = built.execute("SELECT * FROM market_breadth ORDER BY date DESC LIMIT 1").df().iloc[0]
    rets = built.execute("""SELECT ret FROM daily_returns d JOIN dim_ticker t USING (ticker)
                            WHERE NOT t.is_benchmark AND date = (SELECT MAX(date) FROM daily_returns)""").df()["ret"]
    assert b["advancers"] == (rets > 0).sum() and b["decliners"] == (rets < 0).sum()
    assert b["n_stocks"] == 22


def test_monthly_returns_compound_and_flag_partial_month(built):
    px = _px(built, "AAPL")
    m = built.execute("SELECT * FROM monthly_returns WHERE ticker='AAPL' ORDER BY month_start").df()
    month_end = px.resample("ME").last()
    exp = month_end.pct_change()
    row = m[m["month_start"] == m["month_start"].iloc[3]].iloc[0]
    ref = exp[exp.index.to_period("M") == pd.Timestamp(row["month_start"]).to_period("M")].iloc[0]
    assert row["ret"] == pytest.approx(ref)
    assert m["is_partial"].iloc[-1] and not m["is_partial"].iloc[:-1].any()
    first_day = px.index[0]
    assert pd.Timestamp(m["month_start"].iloc[0]) > first_day.replace(day=1)   # first partial month dropped


def test_transform_is_idempotent(built):
    a = built.execute("SELECT * FROM stock_snapshot ORDER BY ticker").df()
    run_transform(built)
    b = built.execute("SELECT * FROM stock_snapshot ORDER BY ticker").df()
    pd.testing.assert_frame_equal(a, b)
