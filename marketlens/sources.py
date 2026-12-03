"""Price sources.

`YFinanceSource` pulls real daily bars from Yahoo Finance. `DemoSource`
generates deterministic, realistic-looking synthetic bars so the whole
pipeline and dashboard run with no internet connection.

Both return a long DataFrame with the columns in PRICE_COLUMNS.
"""

from __future__ import annotations

import logging
import time
import zlib
from datetime import date, timedelta
from typing import Protocol

import numpy as np
import pandas as pd

from .universe import UNIVERSE

log = logging.getLogger(__name__)

FIELDS = ["open", "high", "low", "close", "adj_close", "volume"]
PRICE_COLUMNS = ["ticker", "date", *FIELDS]


class PriceSource(Protocol):
    name: str

    def fetch(self, tickers: list[str], start: date, end: date) -> pd.DataFrame: ...


def empty_prices() -> pd.DataFrame:
    return pd.DataFrame(columns=PRICE_COLUMNS)


# ── Yahoo Finance ────────────────────────────────────────────

_RENAME = {"open": "open", "high": "high", "low": "low", "close": "close",
           "adj close": "adj_close", "adj_close": "adj_close", "volume": "volume"}


def _normalize_one(sub: pd.DataFrame, ticker: str) -> pd.DataFrame:
    sub = sub.copy()
    sub.columns = [_RENAME.get(str(c).strip().lower(), str(c)) for c in sub.columns]
    if "close" not in sub.columns or "adj_close" not in sub.columns:
        return empty_prices()
    for col in FIELDS:
        if col not in sub.columns:
            sub[col] = np.nan
    idx = pd.to_datetime(sub.index)
    if idx.tz is not None:
        idx = idx.tz_localize(None)
    out = sub[FIELDS].apply(pd.to_numeric, errors="coerce")
    out.insert(0, "date", idx.normalize())
    out.insert(0, "ticker", ticker)
    out = out.dropna(subset=["close", "adj_close"]).reset_index(drop=True)
    return out[PRICE_COLUMNS]


def parse_yfinance_frame(raw: pd.DataFrame | None, tickers: list[str]) -> pd.DataFrame:
    """Turn a yfinance download into the long format, whatever its column layout.

    Handles (ticker, field) and (field, ticker) MultiIndex columns and the flat
    layout used for a single ticker. Tickers with no usable rows are omitted.
    """
    if raw is None or raw.empty:
        return empty_prices()
    names = set(tickers)
    parts = []
    if isinstance(raw.columns, pd.MultiIndex):
        level = 0 if names & set(raw.columns.get_level_values(0)) else 1
        for ticker in dict.fromkeys(raw.columns.get_level_values(level)):
            if ticker in names:
                part = _normalize_one(raw.xs(ticker, axis=1, level=level), ticker)
                if not part.empty:
                    parts.append(part)
    elif len(tickers) == 1:
        part = _normalize_one(raw, tickers[0])
        if not part.empty:
            parts.append(part)
    return pd.concat(parts, ignore_index=True) if parts else empty_prices()


class YFinanceSource:
    name = "yfinance"

    def __init__(self, batch_size: int = 25, retries: int = 3):
        self.batch_size = batch_size
        self.retries = retries

    def _download(self, batch: list[str], start: date, end: date) -> pd.DataFrame:
        import yfinance as yf

        for attempt in range(self.retries):
            try:
                raw = yf.download(
                    batch, start=start, end=end + timedelta(days=1),   # `end` is exclusive
                    auto_adjust=False, group_by="ticker", progress=False,
                    threads=True, actions=False,
                )
                return parse_yfinance_frame(raw, batch)
            except Exception as exc:  # network errors, rate limits
                wait = 2 ** attempt
                log.warning("yfinance batch failed (%s); retry %d/%d in %ds",
                            exc, attempt + 1, self.retries, wait)
                time.sleep(wait)
        return empty_prices()

    def fetch(self, tickers: list[str], start: date, end: date) -> pd.DataFrame:
        parts = []
        for i in range(0, len(tickers), self.batch_size):
            batch = tickers[i:i + self.batch_size]
            parts.append(self._download(batch, start, end))
        parts = [p for p in parts if not p.empty]
        return pd.concat(parts, ignore_index=True) if parts else empty_prices()


# ── Synthetic data ───────────────────────────────────────────

ANCHOR = date(2018, 1, 1)

# Typical market sensitivity by sector, used to make the demo betas plausible.
_SECTOR_BETA = {
    "Information Technology": 1.25, "Communication Services": 1.05, "Consumer Discretionary": 1.15,
    "Financials": 1.10, "Health Care": 0.80, "Industrials": 1.05, "Consumer Staples": 0.60,
    "Energy": 1.10, "Utilities": 0.50, "Real Estate": 0.85, "Materials": 1.00,
    "Benchmark": 1.00,
}

_COLS = 8   # columns drawn per ticker-day; fixed so the stream is prefix-stable


def _seed(*parts) -> list[int]:
    return [p if isinstance(p, int) else zlib.crc32(str(p).encode()) for p in parts]


def last_business_day(today: date) -> date:
    d = today
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


class DemoSource:
    """Deterministic synthetic prices.

    One market factor with volatility clustering, one factor per sector, and a
    ticker-specific idiosyncratic component with occasional earnings-style
    jumps. Every random draw is made in a fixed row-major layout, so the series
    for a given seed is identical no matter how far into the future `today` is:
    running the pipeline "tomorrow" appends one new day and leaves history
    untouched, which is what makes incremental loading testable offline.
    """

    name = "demo"

    def __init__(self, universe=UNIVERSE, seed: int = 40, today: date | None = None):
        self.sectors = {t: s for t, _, s, _ in universe}
        self.benchmarks = {t for t, _, _, b in universe if b}
        self.seed = seed
        self.end = last_business_day(today or date.today())
        self.dates = pd.bdate_range(ANCHOR, self.end)
        self._market: np.ndarray | None = None
        self._sector: dict[str, np.ndarray] = {}
        self._vol_mult: np.ndarray | None = None
        self._cache: dict[str, pd.DataFrame] = {}

    # factors
    def _market_returns(self) -> np.ndarray:
        if self._market is None:
            n = len(self.dates)
            draws = np.random.default_rng(_seed(self.seed, "market")).standard_normal((n, 2))
            h = np.zeros(n)
            for t in range(1, n):                      # AR(1) log-volatility -> clustering
                h[t] = 0.985 * h[t - 1] + 0.17 * draws[t, 1]
            self._vol_mult = np.exp(0.35 * h)
            self._market = 0.0004 + 0.0085 * self._vol_mult * draws[:, 0]
        return self._market

    def _sector_returns(self, sector: str) -> np.ndarray:
        if sector not in self._sector:
            z = np.random.default_rng(_seed(self.seed, "sector", sector)).standard_normal(len(self.dates))
            self._sector[sector] = 0.0035 * z
        return self._sector[sector]

    # one ticker
    def _series(self, ticker: str) -> pd.DataFrame:
        if ticker in self._cache:
            return self._cache[ticker]
        n = len(self.dates)
        mkt = self._market_returns()
        rng = np.random.default_rng(_seed(self.seed, "ticker", ticker))
        params = rng.uniform(size=5)                   # fixed-size parameter block first
        z = rng.standard_normal((n, _COLS))
        sector = self.sectors.get(ticker, "Benchmark")

        if ticker in self.benchmarks:
            ret = mkt + 0.0003 * z[:, 0]
            base, base_vol, idio = 300.0, 8e7, 0.0003
        else:
            beta = float(np.clip(_SECTOR_BETA.get(sector, 1.0) + (params[0] - 0.5) * 0.5, 0.3, 1.9))
            idio = 0.008 + params[1] * 0.010
            drift = params[2] * 0.0003
            base = float(np.exp(np.log(10) + params[3] * (np.log(180) - np.log(10))))
            base_vol = float(np.exp(np.log(1.5e6) + params[4] * (np.log(4e7) - np.log(1.5e6))))
            jump = np.where(z[:, 1] > 2.15, 0.05 * z[:, 2], 0.0)        # ~1.6% of days
            ret = (drift + beta * mkt + self._sector_returns(sector)
                   + idio * (0.6 + 0.4 * self._vol_mult) * z[:, 0] + jump)
        ret = np.clip(ret, -0.35, 0.35)

        close = base * np.cumprod(1 + ret)
        prev = np.concatenate([[base], close[:-1]])
        open_ = prev * (1 + 0.002 * z[:, 3])
        high = np.maximum(open_, close) * (1 + 0.3 * idio * np.abs(z[:, 4]) + 0.001)
        low = np.minimum(open_, close) * (1 - 0.3 * idio * np.abs(z[:, 5]) - 0.001)
        volume = base_vol * np.exp(0.3 * z[:, 6]) * (1 + 8 * np.abs(ret))

        frame = pd.DataFrame({
            "ticker": ticker, "date": self.dates,
            "open": open_, "high": high, "low": low, "close": close, "adj_close": close,
            "volume": volume.astype("int64"),
        })
        self._cache[ticker] = frame
        return frame

    def fetch(self, tickers: list[str], start: date, end: date) -> pd.DataFrame:
        lo, hi = pd.Timestamp(start), pd.Timestamp(min(end, self.end))
        parts = []
        for t in tickers:
            if t not in self.sectors:
                continue
            f = self._series(t)
            parts.append(f[(f["date"] >= lo) & (f["date"] <= hi)])
        return pd.concat(parts, ignore_index=True)[PRICE_COLUMNS] if parts else empty_prices()
