"""Technical indicators, computed in Python.

Pure functions of a price Series. Wilder smoothing for RSI, standard (12, 26, 9)
MACD, and 20-day +/-2 sigma Bollinger Bands.
"""

from __future__ import annotations

import pandas as pd


def sma(series: pd.Series, window: int) -> pd.Series:
    return series.rolling(window).mean()


def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()


def rsi(close: pd.Series, window: int = 14) -> pd.Series:
    """Wilder's Relative Strength Index, 0-100. NaN until `window` changes are available."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()
    avg_loss = loss.ewm(alpha=1 / window, adjust=False, min_periods=window).mean()
    rs = avg_gain / avg_loss
    out = 100 - 100 / (1 + rs)
    out[(avg_loss == 0) & (avg_gain > 0)] = 100.0     # pure uptrend: RS is infinite
    out[(avg_loss == 0) & (avg_gain == 0)] = 50.0     # flat: no information
    return out.where(avg_gain.notna())


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return pd.DataFrame({"macd": line, "macd_signal": sig, "macd_hist": line - sig})


def bollinger(close: pd.Series, window: int = 20, n_std: float = 2.0) -> pd.DataFrame:
    mid = close.rolling(window).mean()
    sd = close.rolling(window).std(ddof=0)
    return pd.DataFrame({"bb_mid": mid, "bb_upper": mid + n_std * sd, "bb_lower": mid - n_std * sd})


INDICATOR_COLUMNS = ["ticker", "date", "rsi14", "macd", "macd_signal", "macd_hist",
                     "bb_mid", "bb_upper", "bb_lower"]


def indicator_frame(close: pd.Series) -> pd.DataFrame:
    """All indicators for one price series, indexed like the input."""
    out = pd.DataFrame({"rsi14": rsi(close)})
    return out.join(macd(close)).join(bollinger(close))


def compute_all(prices: pd.DataFrame) -> pd.DataFrame:
    """Indicators for every ticker.

    `prices` needs columns ticker, date, close (adjusted). Returns one row per
    ticker-date with the columns in INDICATOR_COLUMNS.
    """
    parts = []
    for ticker, grp in prices.sort_values(["ticker", "date"]).groupby("ticker", sort=False):
        ind = indicator_frame(grp["close"].astype(float).reset_index(drop=True))
        ind.insert(0, "date", grp["date"].to_numpy())
        ind.insert(0, "ticker", ticker)
        parts.append(ind)
    if not parts:
        return pd.DataFrame(columns=INDICATOR_COLUMNS)
    return pd.concat(parts, ignore_index=True)[INDICATOR_COLUMNS]
