"""Page 1: Market overview."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard import common
from dashboard.glossary import tip
from dashboard.theme import BLUE, DIVERGING, GAIN, GREY, LOSS, ORANGE, PAGE, style_fig

PERIODS = {"1D": "ret_1d", "1W": "ret_1w", "1M": "ret_1m", "3M": "ret_3m", "YTD": "ret_ytd", "1Y": "ret_1y"}

common.page_header("Market overview",
                   "How the market, its 11 sectors and 100 large US stocks are doing, in one view.")

snap = common.query("SELECT * FROM stock_snapshot")
stocks = snap[~snap["is_benchmark"]].copy()
spy = snap[snap["is_benchmark"]].iloc[0]
breadth = common.query("SELECT * FROM market_breadth ORDER BY date")
latest = breadth.iloc[-1]

# ---- headline numbers -----------------------------------------------------------
c = st.columns(5)
c[0].metric("S&P 500 (SPY) today", common.pct(spy["ret_1d"], 2), help="Daily change of the SPY fund, which tracks the S&P 500.")
c[1].metric("SPY past month", common.pct(spy["ret_1m"]), help=tip("return"))
c[2].metric("SPY year to date", common.pct(spy["ret_ytd"]), help=tip("return"))
c[3].metric("Above 200-day avg", f"{latest['pct_above_sma200']:.0f}%", help=tip("above_sma"))
c[4].metric("Up / down today", f"{int(latest['advancers'])} / {int(latest['decliners'])}",
            help="Stocks that rose vs fell today, out of the 100 tracked.")

period = st.segmented_control("Period", list(PERIODS), default="1D", key="ov_period",
                              help="Choose the time window for the charts and tables below.") or "1D"
col = PERIODS[period]

# ---- sector performance ---------------------------------------------------------------
left, right = st.columns([2, 3], gap="large")
with left:
    st.subheader("Sector performance")
    sec = common.query("SELECT * FROM sector_performance")[["sector", "n_stocks", col]].dropna().sort_values(col)
    fig = go.Figure(go.Bar(
        x=sec[col], y=sec["sector"], orientation="h",
        marker=dict(color=[GAIN if v >= 0 else LOSS for v in sec[col]], cornerradius=3),
        text=[common.pct(v) for v in sec[col]], textposition="outside", cliponaxis=False,
        hovertemplate="%{y}: %{text}<extra></extra>"))
    style_fig(fig, height=400, hover="closest")
    fig.update_xaxes(tickformat=".1%", showgrid=True, zeroline=True, zerolinecolor=GREY, zerolinewidth=1,
                     range=[min(sec[col].min() * 1.5, -0.45 * sec[col].abs().max(), -0.001), max(sec[col].max() * 1.6, 0.001)])
    fig.update_yaxes(showgrid=False)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.caption(f"Average {period} return by sector. " + tip("sector"))

with right:
    st.subheader("Market heatmap")
    d = stocks.dropna(subset=[col, "dollar_volume_20d"]).copy()
    lim = max(float(np.nanpercentile(d[col].abs(), 90)), 0.005)
    sec_avg = d.groupby("sector")[col].mean()
    sec_val = d.groupby("sector")["dollar_volume_20d"].sum()
    labels = ["Market"] + list(sec_val.index) + list(d["ticker"])
    values = [float(sec_val.sum())] + list(sec_val.values) + list(d["dollar_volume_20d"])
    colors = [0.0] + list(sec_avg.reindex(sec_val.index).values) + list(d[col])
    text = [""] + [common.pct(v) for v in sec_avg.reindex(sec_val.index)] + [common.pct(v) for v in d[col]]
    names = [""] + [""] * len(sec_val) + list(d["name"])
    ids = ["Market"] + [f"s:{s}" for s in sec_val.index] + list(d["ticker"])
    parents = [""] + ["Market"] * len(sec_val) + [f"s:{s}" for s in d["sector"]]
    fig = go.Figure(go.Treemap(
        ids=ids, labels=labels, parents=parents, values=values, branchvalues="total",
        marker=dict(colors=colors, colorscale=DIVERGING, cmid=0, cmin=-lim, cmax=lim,
                    line=dict(width=1.5, color=PAGE)),
        customdata=np.column_stack([text, names]), texttemplate="<b>%{label}</b><br>%{customdata[0]}",
        hovertemplate="<b>%{label}</b> %{customdata[1]}<br>" + period + " return: %{customdata[0]}<extra></extra>",
        textfont=dict(size=13, color="#ffffff"), pathbar=dict(visible=False), tiling=dict(pad=2)))
    style_fig(fig, height=400, hover="closest")
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    st.caption(f"{period} return per stock (blue = up, red = down, grey = flat). " + tip("treemap"))

# ---- breadth ----------------------------------------------------------------------
st.subheader("Market breadth")
b1, b2 = st.columns(2, gap="large")
recent = breadth.tail(252).copy()
with b1:
    fig = go.Figure()
    for name, colname, color in (("Above 50-day avg", "pct_above_sma50", BLUE), ("Above 200-day avg", "pct_above_sma200", ORANGE)):
        fig.add_scatter(x=recent["date"], y=recent[colname], name=name, mode="lines", line=dict(width=2, color=color),
                        hovertemplate="%{y:.0f}%")
    style_fig(fig, "Share of stocks above their moving averages (past year)", height=350)
    fig.update_layout(legend=dict(orientation="h", y=-0.15, x=0, xanchor="left"))
    fig.update_yaxes(ticksuffix="%", range=[0, 100])
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
with b2:
    r30 = breadth.tail(30)
    fig = go.Figure()
    fig.add_bar(x=r30["date"], y=r30["advancers"], name="Advancers", marker=dict(color=GAIN, cornerradius=2))
    fig.add_bar(x=r30["date"], y=-r30["decliners"], name="Decliners", marker=dict(color=LOSS, cornerradius=2),
                customdata=r30["decliners"], hovertemplate="%{customdata}")
    style_fig(fig, "Stocks up vs down each day (past 30 days)", height=350)
    fig.update_layout(legend=dict(orientation="h", y=-0.15, x=0, xanchor="left"))
    fig.update_layout(barmode="relative", bargap=0.25)
    top = int(np.ceil(max(r30["advancers"].max(), r30["decliners"].max()) / 20.0) * 20)
    ticks = list(range(-top, top + 1, 20))
    fig.update_yaxes(tickvals=ticks, ticktext=[str(abs(t)) for t in ticks])
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
m = st.columns(3)
m[0].metric("New 52-week highs", int(latest["new_highs_52w"]), help=tip("new_highs"))
m[1].metric("New 52-week lows", int(latest["new_lows_52w"]), help=tip("new_highs"))
m[2].metric("Stocks tracked", int(latest["n_stocks"]))
st.caption(tip("breadth"))

# ---- movers -----------------------------------------------------------------------
st.subheader(f"Top movers ({period})")
cols = {"ticker": "Ticker", "name": "Company", col: "Return", "close": "Price"}
cfg = {"Return": st.column_config.NumberColumn(format="percent", help=tip("return")),
       "Price": st.column_config.NumberColumn(format="$%.2f")}
mv = stocks.dropna(subset=[col])[list(cols)].rename(columns=cols)
g, l = st.columns(2, gap="large")
with g:
    st.markdown("**Biggest gainers**")
    st.dataframe(mv.nlargest(8, "Return"), hide_index=True, width="stretch", column_config=cfg)
with l:
    st.markdown("**Biggest decliners**")
    st.dataframe(mv.nsmallest(8, "Return"), hide_index=True, width="stretch", column_config=cfg)
