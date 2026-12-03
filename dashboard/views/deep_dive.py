"""Page 2: Stock deep-dive."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from dashboard import common
from dashboard.glossary import tip
from dashboard.theme import BLUE, DIVERGING, GAIN, GREY, GRID, LOSS, NAVY, ORANGE, VIOLET, style_fig
from marketlens import metrics
from marketlens.config import BENCHMARK

RANGES = {"3M": 63, "6M": 126, "1Y": 252, "3Y": 756, "Max": None}

common.page_header("Stock deep-dive", "Price, technical indicators, risk and how a stock compares with the market.")

opts = common.ticker_options()
labels = {r.ticker: f"{r.ticker}  ·  {r['name']}" for _, r in opts.iterrows()}
default = list(labels).index("AAPL") if "AAPL" in labels else 0
c1, c2 = st.columns([2, 3])
ticker = c1.selectbox("Stock", list(labels), index=default, format_func=labels.get)
span = c2.segmented_control("Window", list(RANGES), default="1Y", key="dd_range",
                            help="How much history to show. Risk numbers use the same window.") or "1Y"

df = common.query("""SELECT f.date, f.open, f.high, f.low, f.close, f.volume, f.sma_50, f.sma_200, f.ret,
                            i.rsi14, i.macd, i.macd_signal, i.macd_hist, i.bb_upper, i.bb_lower, i.bb_mid
                     FROM price_features f JOIN indicators i USING (ticker, date)
                     WHERE f.ticker = ? ORDER BY f.date""", [ticker])
bench = common.query("SELECT date, close, ret FROM daily_returns WHERE ticker = ? ORDER BY date", [BENCHMARK])
row = common.query("SELECT * FROM stock_snapshot WHERE ticker = ?", [ticker]).iloc[0]

n = RANGES[span]
view = df.tail(n).reset_index(drop=True) if n else df
bview = bench[bench["date"].isin(view["date"])].reset_index(drop=True)

st.markdown(f"### {row['name']} ({ticker})  <span class='ml-pill'>{row['sector']}</span>", unsafe_allow_html=True)
m = st.columns(6)
m[0].metric("Price", f"${row['close']:,.2f}", common.pct(row["ret_1d"], 2), delta_color="blue" if row["ret_1d"] >= 0 else "red", help="Latest close, adjusted for splits and dividends.")
m[1].metric("1-year return", common.pct(row["ret_1y"]), help=tip("return"))
m[2].metric("Volatility (1y)", common.pct(row["vol_1y"], 1, signed=False), help=tip("volatility"))
m[3].metric("Beta (1y)", common.num(row["beta_1y"]), help=tip("beta"))
m[4].metric("RSI (14)", common.num(row["rsi14"], 0), help=tip("rsi"))
m[5].metric("Off 52w high", common.pct(row["pct_from_high_52w"]), help=tip("pct_from_high"))

# ---- price + indicators ---------------------------------------------------------------
st.subheader("Price and indicators")
t1, t2, t3 = st.columns(3)
show_ma = t1.checkbox("Moving averages (50 / 200-day)", value=True, help=tip("sma"))
show_bb = t2.checkbox("Bollinger Bands", value=False, help=tip("bollinger"))
show_vol = t3.checkbox("Volume", value=True)

fig = make_subplots(rows=4, cols=1, shared_xaxes=True, vertical_spacing=0.025,
                    row_heights=[0.5, 0.12 if show_vol else 0.001, 0.19, 0.19])
fig.add_trace(go.Candlestick(
    x=view["date"], open=view["open"], high=view["high"], low=view["low"], close=view["close"], name="Price",
    increasing=dict(line=dict(color=GAIN, width=1), fillcolor=GAIN),
    decreasing=dict(line=dict(color=LOSS, width=1), fillcolor=LOSS)), row=1, col=1)
if show_ma:
    fig.add_scatter(x=view["date"], y=view["sma_50"], name="50-day avg", mode="lines", line=dict(color=ORANGE, width=1.6), row=1, col=1)
    fig.add_scatter(x=view["date"], y=view["sma_200"], name="200-day avg", mode="lines", line=dict(color=VIOLET, width=1.6), row=1, col=1)
if show_bb:
    fig.add_scatter(x=view["date"], y=view["bb_upper"], name="Upper band", mode="lines", line=dict(color=GREY, width=1, dash="dot"), row=1, col=1)
    fig.add_scatter(x=view["date"], y=view["bb_lower"], name="Lower band", mode="lines", line=dict(color=GREY, width=1, dash="dot"),
                    fill="tonexty", fillcolor="rgba(156,156,156,0.10)", row=1, col=1)
if show_vol:
    fig.add_bar(x=view["date"], y=view["volume"], name="Volume", marker=dict(color="#5a6272"), row=2, col=1)
fig.add_scatter(x=view["date"], y=view["rsi14"], name="RSI", mode="lines", line=dict(color=BLUE, width=1.6), row=3, col=1)
for lvl in (30, 70):
    fig.add_hline(y=lvl, line=dict(color=GREY, width=1, dash="dot"), row=3, col=1)
hist_colors = [GAIN if v >= 0 else LOSS for v in view["macd_hist"].fillna(0)]
fig.add_bar(x=view["date"], y=view["macd_hist"], name="MACD histogram", marker=dict(color=hist_colors), row=4, col=1)
fig.add_scatter(x=view["date"], y=view["macd"], name="MACD", mode="lines", line=dict(color=BLUE, width=1.4), row=4, col=1)
fig.add_scatter(x=view["date"], y=view["macd_signal"], name="Signal", mode="lines", line=dict(color=ORANGE, width=1.4), row=4, col=1)

all_days = pd.bdate_range(view["date"].min(), view["date"].max())
missing = all_days.difference(pd.DatetimeIndex(view["date"])).strftime("%Y-%m-%d").tolist()
style_fig(fig, height=760, hover="x")
fig.update_layout(xaxis_rangeslider_visible=False, bargap=0.15,
                  legend=dict(orientation="h", y=1.02, x=0, xanchor="left"))
fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"]), dict(values=missing)], showgrid=False)
fig.update_yaxes(title_text="Price ($)", row=1, col=1)
fig.update_yaxes(title_text="RSI", range=[0, 100], tickvals=[30, 70], row=3, col=1)
fig.update_yaxes(title_text="MACD", row=4, col=1)
if not show_vol:
    fig.update_yaxes(visible=False, row=2, col=1)
st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
with st.expander("How to read these indicators"):
    st.markdown(f"- **Candles:** each bar is one day; blue closed higher than it opened, red lower.\n"
                f"- **Moving averages:** {tip('sma')}\n- **Bollinger Bands:** {tip('bollinger')}\n"
                f"- **RSI:** {tip('rsi')}\n- **MACD:** {tip('macd')}")

# ---- risk -------------------------------------------------------------------------
st.subheader(f"Risk and return ({span} window)")
rets = view.set_index("date")["ret"].iloc[1:]
brets = bview.set_index("date")["ret"].iloc[1:]
perf = metrics.performance_summary(rets)
ba = metrics.beta_alpha(rets, brets)
if len(rets) < 60:
    st.info("Too little history in this window for stable risk numbers; try a longer window.")
r1 = st.columns(5)
r1[0].metric("Total return", common.pct(perf["total_return"]), help=tip("return"))
r1[1].metric("Annualised return", common.pct(perf["cagr"]), help=tip("cagr"))
r1[2].metric("Volatility", common.pct(perf["ann_vol"], 1, signed=False), help=tip("volatility"))
r1[3].metric("Sharpe ratio", common.num(perf["sharpe"]), help=tip("sharpe"))
r1[4].metric("Sortino ratio", common.num(perf["sortino"]), help=tip("sortino"))
r2 = st.columns(5)
r2[0].metric("Max drawdown", common.pct(perf["max_drawdown"]), help=tip("max_drawdown"))
r2[1].metric("Daily VaR (95%)", common.pct(-perf["var_95"], 2), help=tip("var"))
r2[2].metric("Daily CVaR (95%)", common.pct(-perf["cvar_95"], 2), help=tip("cvar"))
r2[3].metric(f"Beta vs {BENCHMARK}", common.num(ba["beta"]), help=tip("beta"))
r2[4].metric("Alpha (yearly)", common.pct(ba["alpha"]), help=tip("alpha"))

# ---- drawdown + vs benchmark --------------------------------------------------------
d1, d2 = st.columns(2, gap="large")
with d1:
    level = view.set_index("date")["close"]
    dd = metrics.drawdown_series(level)
    fig = go.Figure(go.Scatter(x=dd.index, y=dd.values, mode="lines", fill="tozeroy", name="Drawdown",
                               line=dict(color=LOSS, width=1.5), fillcolor="rgba(235,98,99,0.18)",
                               hovertemplate="%{y:.1%}"))
    style_fig(fig, "Drawdown: distance below the previous high", height=320)
    fig.update_yaxes(tickformat=".0%")
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.caption(tip("drawdown"))
with d2:
    both = pd.concat([view.set_index("date")["close"].rename(ticker),
                      bview.set_index("date")["close"].rename(BENCHMARK)], axis=1).dropna()
    both = both / both.iloc[0] * 100
    fig = go.Figure()
    fig.add_scatter(x=both.index, y=both[ticker], name=ticker, mode="lines", line=dict(color=BLUE, width=2))
    if ticker != BENCHMARK:
        fig.add_scatter(x=both.index, y=both[BENCHMARK], name=f"{BENCHMARK} (market)", mode="lines", line=dict(color=ORANGE, width=2))
    style_fig(fig, f"Growth of $100 vs the market ({span})", height=320)
    fig.update_yaxes(tickprefix="$")
    fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    if ticker != BENCHMARK and len(both) > 1:
        diff = both[ticker].iloc[-1] / 100 - both[BENCHMARK].iloc[-1] / 100
        word = "ahead of" if diff >= 0 else "behind"
        st.caption(f"Over this window {ticker} finished {abs(diff) * 100:.1f} percentage points {word} the market. "
                   f"Correlation with the market: {common.num(ba['correlation'])}. " + tip("correlation"))

# ---- monthly returns --------------------------------------------------------------------
st.subheader("Monthly returns")
mr = common.query("SELECT year, month, ret FROM monthly_returns WHERE ticker = ?", [ticker])
if mr.empty:
    st.info("Not enough history for monthly returns.")
else:
    grid = mr.pivot(index="year", columns="month", values="ret").reindex(columns=range(1, 13)).sort_index(ascending=False)
    lim = max(float(np.nanpercentile(np.abs(grid.to_numpy()), 95)), 0.02)
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    text = grid.map(lambda v: "" if pd.isna(v) else f"{v * 100:+.1f}%")
    fig = go.Figure(go.Heatmap(z=grid.values, x=names, y=[str(y) for y in grid.index], text=text.values,
                               texttemplate="%{text}", textfont=dict(size=11, color="#ffffff"), colorscale=DIVERGING, zmid=0,
                               zmin=-lim, zmax=lim, xgap=2, ygap=2, showscale=False,
                               hovertemplate="%{y} %{x}: %{text}<extra></extra>"))
    style_fig(fig, height=60 + 44 * len(grid), hover="closest")
    fig.update_yaxes(type="category", showgrid=False)
    fig.update_xaxes(side="top", showgrid=False)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.caption(tip("monthly") + " The current month is still in progress.")
