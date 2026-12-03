"""Return and risk statistics (pure functions, used by the dashboard's deep-dive page).

Conventions: simple daily returns on adjusted prices, 252 trading days a year,
Sharpe/Sortino against a constant annual risk-free rate, VaR/CVaR historical
and reported as positive 1-day loss fractions.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import RISK_FREE_RATE, TRADING_DAYS

NAN = float("nan")


def cagr(returns: pd.Series) -> float:
    r = returns.dropna()
    if r.empty:
        return NAN
    growth = float((1 + r).prod())
    if growth <= 0:
        return -1.0
    return growth ** (TRADING_DAYS / len(r)) - 1


def annual_vol(returns: pd.Series) -> float:
    r = returns.dropna()
    return float(r.std(ddof=1) * np.sqrt(TRADING_DAYS)) if len(r) >= 2 else NAN


def sharpe(returns: pd.Series, rf: float = RISK_FREE_RATE) -> float:
    r = returns.dropna()
    if len(r) < 2:
        return NAN
    sd = r.std(ddof=1)
    if not sd > 0:
        return NAN
    return float((r - rf / TRADING_DAYS).mean() / sd * np.sqrt(TRADING_DAYS))


def sortino(returns: pd.Series, rf: float = RISK_FREE_RATE) -> float:
    r = returns.dropna()
    if len(r) < 2:
        return NAN
    excess = r - rf / TRADING_DAYS
    downside = np.minimum(excess.to_numpy(), 0.0)
    dd = float(np.sqrt((downside ** 2).mean()) * np.sqrt(TRADING_DAYS))
    return float(excess.mean() * TRADING_DAYS / dd) if dd > 0 else NAN


def drawdown_series(level: pd.Series) -> pd.Series:
    """Drawdown from the running peak, as a non-positive fraction."""
    return level / level.cummax() - 1


def max_drawdown(level) -> float:
    x = np.asarray(level, dtype=float)
    if x.size == 0:
        return NAN
    return float((x / np.maximum.accumulate(x) - 1).min())


def var_cvar(returns: pd.Series, level: float = 0.95) -> tuple[float, float]:
    """Historical 1-day VaR and CVaR (expected shortfall) as positive loss fractions."""
    r = returns.dropna()
    if len(r) < 20:
        return NAN, NAN
    q = r.quantile(1 - level)
    return float(-q), float(-r[r <= q].mean())


def beta_alpha(asset: pd.Series, benchmark: pd.Series, rf: float = RISK_FREE_RATE,
               min_obs: int = 30) -> dict:
    """OLS beta, annualised Jensen's alpha, correlation and R^2 against a benchmark."""
    empty = {"beta": NAN, "alpha": NAN, "correlation": NAN, "r_squared": NAN}
    joined = pd.concat([asset, benchmark], axis=1, join="inner").dropna()
    if len(joined) < min_obs:
        return {**empty, "n": len(joined)}
    a, b = joined.iloc[:, 0].to_numpy(), joined.iloc[:, 1].to_numpy()
    var_b = np.var(b, ddof=1)
    if not var_b > 0:
        return {**empty, "n": len(joined)}
    beta = float(np.cov(a, b, ddof=1)[0, 1] / var_b)
    rf_d = rf / TRADING_DAYS
    alpha = float((np.mean(a - rf_d) - beta * np.mean(b - rf_d)) * TRADING_DAYS)
    corr = float(np.corrcoef(a, b)[0, 1])
    return {"beta": beta, "alpha": alpha, "correlation": corr, "r_squared": corr ** 2,
            "n": len(joined)}


def performance_summary(returns: pd.Series, rf: float = RISK_FREE_RATE) -> dict:
    keys = ["total_return", "cagr", "ann_vol", "sharpe", "sortino",
            "max_drawdown", "var_95", "cvar_95"]
    r = returns.dropna().astype(float)
    if len(r) < 2:
        return {k: NAN for k in keys}
    level = np.concatenate([[1.0], (1 + r).cumprod().to_numpy()])
    var95, cvar95 = var_cvar(r)
    return {
        "total_return": float(level[-1] - 1),
        "cagr": cagr(r),
        "ann_vol": annual_vol(r),
        "sharpe": sharpe(r, rf),
        "sortino": sortino(r, rf),
        "max_drawdown": max_drawdown(level),
        "var_95": var95,
        "cvar_95": cvar95,
    }
