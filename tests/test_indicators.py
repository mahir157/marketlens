import numpy as np
import pandas as pd
import pytest

from marketlens.indicators import bollinger, compute_all, ema, macd, rsi, sma


def test_sma_matches_manual():
    s = pd.Series(range(1, 11), dtype=float)
    assert sma(s, 5).iloc[-1] == pytest.approx(8.0)
    assert sma(s, 5).iloc[:4].isna().all()


def test_rsi_extremes():
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert rsi(up).iloc[-1] == pytest.approx(100.0)
    down = pd.Series(np.arange(60, 1, -1, dtype=float))
    assert rsi(down).iloc[-1] == pytest.approx(0.0, abs=1e-6)
    assert rsi(pd.Series([10.0] * 40)).iloc[-1] == pytest.approx(50.0)


def test_rsi_bounded_on_random_walk():
    rng = np.random.default_rng(1)
    s = pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.01, 500)))
    r = rsi(s).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_macd_is_fast_minus_slow_ema():
    rng = np.random.default_rng(2)
    s = pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.01, 200)))
    m = macd(s)
    assert m["macd"].iloc[-1] == pytest.approx(ema(s, 12).iloc[-1] - ema(s, 26).iloc[-1])
    assert m["macd_hist"].iloc[-1] == pytest.approx(m["macd"].iloc[-1] - m["macd_signal"].iloc[-1])


def test_bollinger_bands_ordered_and_width():
    rng = np.random.default_rng(3)
    s = pd.Series(100 * np.cumprod(1 + rng.normal(0, 0.01, 100)))
    b = bollinger(s).dropna()
    assert (b["bb_lower"] <= b["bb_mid"]).all() and (b["bb_mid"] <= b["bb_upper"]).all()
    last = s.iloc[-20:]
    assert b["bb_upper"].iloc[-1] - b["bb_mid"].iloc[-1] == pytest.approx(2 * last.std(ddof=0)) or \
           b["bb_upper"].iloc[-1] - b["bb_mid"].iloc[-1] == pytest.approx(2 * last.std(ddof=1))


def test_compute_all_one_row_per_ticker_date():
    dates = pd.bdate_range("2024-01-01", periods=60)
    prices = pd.concat([pd.DataFrame({"ticker": t, "date": dates, "close": np.linspace(10, 20, 60)})
                        for t in ("A", "B")])
    out = compute_all(prices)
    assert len(out) == 120
    assert list(out.columns[:2]) == ["ticker", "date"]
