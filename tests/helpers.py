"""Test doubles for price sources."""
import pandas as pd

from marketlens.sources import DemoSource


class RestatedSource:
    """Wraps a source and rewrites history before `effective` like a split or dividend would.

    mode="split":    open/high/low/close/adj_close all scaled by `factor`, volume by 1/factor
    mode="dividend": only adj_close scaled (close is untouched)
    """

    name = "restated"

    def __init__(self, inner: DemoSource, ticker: str, effective, factor: float, mode: str = "split"):
        self.inner, self.ticker, self.effective = inner, ticker, pd.Timestamp(effective)
        self.factor, self.mode = factor, mode

    def fetch(self, tickers, start, end):
        df = self.inner.fetch(tickers, start, end).copy()
        m = (df["ticker"] == self.ticker) & (df["date"] < self.effective)
        if self.mode == "split":
            for c in ("open", "high", "low", "close", "adj_close"):
                df.loc[m, c] *= self.factor
            df.loc[m, "volume"] = (df.loc[m, "volume"] / self.factor).astype("int64")
        else:
            df.loc[m, "adj_close"] *= self.factor
        return df


class SpikeSource:
    """Wraps a source and injects one absurd price jump (a bad tick)."""

    name = "spike"

    def __init__(self, inner: DemoSource, ticker: str, on_date, factor: float = 3.0):
        self.inner, self.ticker, self.on = inner, ticker, pd.Timestamp(on_date)
        self.factor = factor

    def fetch(self, tickers, start, end):
        df = self.inner.fetch(tickers, start, end).copy()
        m = (df["ticker"] == self.ticker) & (df["date"] >= self.on)
        for c in ("open", "high", "low", "close", "adj_close"):
            df.loc[m, c] *= self.factor
        return df


class EmptySource:
    name = "empty"

    def fetch(self, tickers, start, end):
        from marketlens.sources import empty_prices
        return empty_prices()
