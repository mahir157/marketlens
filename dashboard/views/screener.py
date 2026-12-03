"""Page 3: Screener."""

import pandas as pd
import streamlit as st

from dashboard import common
from dashboard.glossary import tip

common.page_header("Stock screener", "Filter the 100 stocks by trend, momentum, risk and size, then download the results.")

snap = common.query("SELECT * FROM stock_snapshot")
df = snap[~snap["is_benchmark"]].copy()
sectors = sorted(df["sector"].unique())

DEFAULTS = {"sc_search": "", "sc_sectors": [], "sc_trend": "Any", "sc_rsi": (0, 100), "sc_ret1m": (-50, 100),
            "sc_ret1y": (-100, 300), "sc_vol": (0, 100), "sc_beta": (-3.0, 5.0), "sc_high": 100, "sc_dv": 0}
PRESETS = {
    "None": {},
    "Oversold (RSI under 30)": {"sc_rsi": (0, 30)},
    "Overbought (RSI over 70)": {"sc_rsi": (70, 100)},
    "Uptrend, near 52-week high": {"sc_trend": "Above 200-day", "sc_high": 5},
    "Low volatility (under 25%)": {"sc_vol": (0, 25)},
    "High momentum (1-month gain over 8%)": {"sc_ret1m": (8, 100), "sc_trend": "Above 200-day"},
    "Downtrend (below 200-day average)": {"sc_trend": "Below 200-day"},
}
for k, v in DEFAULTS.items():
    st.session_state.setdefault(k, v)


def apply_preset() -> None:
    for k, v in DEFAULTS.items():
        st.session_state[k] = v
    for k, v in PRESETS[st.session_state["sc_preset"]].items():
        st.session_state[k] = v


st.selectbox("Quick screen", list(PRESETS), key="sc_preset", on_change=apply_preset,
             help="One-click starting points. You can still adjust any filter afterwards.")

with st.container(border=True):
    a, b, c = st.columns(3)
    a.text_input("Search ticker or company", key="sc_search", placeholder="e.g. AAPL or Apple")
    b.multiselect("Sectors", sectors, key="sc_sectors", placeholder="All sectors")
    c.selectbox("Long-term trend", ["Any", "Above 200-day", "Below 200-day"], key="sc_trend", help=tip("sma"))
    d, e, f = st.columns(3)
    d.slider("RSI (14-day)", 0, 100, key="sc_rsi", help=tip("rsi"))
    e.slider("1-month return (%)", -50, 100, key="sc_ret1m", help=tip("return"))
    f.slider("1-year return (%)", -100, 300, key="sc_ret1y", help=tip("return"))
    g, h, i = st.columns(3)
    g.slider("Volatility (%)", 0, 100, key="sc_vol", help=tip("volatility"))
    h.slider("Beta", -3.0, 5.0, step=0.1, key="sc_beta", help=tip("beta"))
    i.slider("Max distance below 52-week high (%)", 0, 100, key="sc_high", help=tip("pct_from_high"))

s = st.session_state
mask = pd.Series(True, index=df.index)
if s["sc_search"].strip():
    q = s["sc_search"].strip().lower()
    mask &= df["ticker"].str.lower().str.contains(q, regex=False) | df["name"].str.lower().str.contains(q, regex=False)
if s["sc_sectors"]:
    mask &= df["sector"].isin(s["sc_sectors"])
if s["sc_trend"] == "Above 200-day":
    mask &= df["above_sma_200"].fillna(False)
elif s["sc_trend"] == "Below 200-day":
    mask &= ~df["above_sma_200"].fillna(True)


def between(col, key, scale=1.0):
    """Range filter that is switched off while its slider sits at the full default range,
    so untouched sliders can never hide a stock (even one with an extreme value)."""
    lo, hi = s[key]
    if (lo, hi) == DEFAULTS[key]:
        return pd.Series(True, index=df.index)
    return df[col].isna() | ((df[col] * scale >= lo) & (df[col] * scale <= hi))


mask &= between("rsi14", "sc_rsi")
mask &= between("ret_1m", "sc_ret1m", scale=100)
mask &= between("ret_1y", "sc_ret1y", scale=100)
mask &= between("vol_1y", "sc_vol", scale=100)
mask &= between("beta_1y", "sc_beta")
if s["sc_high"] < DEFAULTS["sc_high"]:
    mask &= df["pct_from_high_52w"].isna() | (df["pct_from_high_52w"] * -100 <= s["sc_high"])
res = df[mask].sort_values("ret_1y", ascending=False)

st.markdown(f"**{len(res)}** of {len(df)} stocks match")

show = {"ticker": "Ticker", "name": "Company", "sector": "Sector", "close": "Price", "ret_1d": "1D", "ret_1m": "1M",
        "ret_3m": "3M", "ret_ytd": "YTD", "ret_1y": "1Y", "vol_1y": "Volatility", "beta_1y": "Beta", "rsi14": "RSI",
        "pct_from_high_52w": "From 52w high", "max_dd_1y": "Max drawdown 1Y", "above_sma_200": "Above 200d",
        "dollar_volume_20d": "Avg $ volume"}
full = res[list(show)].rename(columns=show)
hidden = ["3M", "Max drawdown 1Y", "Avg $ volume"]
table = full.drop(columns=hidden)
pc = lambda h=None: st.column_config.NumberColumn(format="percent", help=h)           # noqa: E731
cfg = {"Price": st.column_config.NumberColumn(format="$%.2f"), "1D": pc(), "1M": pc(), "3M": pc(), "YTD": pc(),
       "1Y": pc(tip("return")), "Volatility": pc(tip("volatility")), "Beta": st.column_config.NumberColumn(format="%.2f", help=tip("beta")),
       "RSI": st.column_config.NumberColumn(format="%.0f", help=tip("rsi")), "From 52w high": pc(tip("pct_from_high")),
       "Max drawdown 1Y": pc(tip("max_drawdown")), "Above 200d": st.column_config.CheckboxColumn(help=tip("sma")),
       "Avg $ volume": st.column_config.NumberColumn(format="compact", help=tip("dollar_volume"))}
st.dataframe(table, hide_index=True, width="stretch", height=520, column_config=cfg)

csv = full.round(6).to_csv(index=False).encode()
st.download_button("Download results (CSV)", csv, file_name="marketlens_screener.csv", mime="text/csv",
                   disabled=res.empty, help="Downloads every filtered row with a few extra columns (3M return, max drawdown, average dollar volume). Returns are decimals: 0.05 = 5%.")
with st.expander("What do these columns mean?"):
    for k, label in (("return", "Returns (1D to 1Y)"), ("volatility", "Volatility"), ("beta", "Beta"), ("rsi", "RSI"),
                     ("pct_from_high", "From 52w high"), ("max_drawdown", "Max drawdown"), ("sma", "Above 200d"),
                     ("dollar_volume", "Avg $ volume")):
        st.markdown(f"**{label}:** {tip(k)}")
