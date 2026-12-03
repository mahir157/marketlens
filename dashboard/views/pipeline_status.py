"""Page 4: Pipeline health."""

import pandas as pd
import streamlit as st

from dashboard import common

common.page_header("Pipeline", "How fresh the data is, and the automated checks that run before anything is published.")

meta = common.info()
runs = common.query("SELECT * FROM pipeline_runs ORDER BY started_at DESC LIMIT 20")
last_id = meta.get("last_run_id")
dq = common.query("SELECT layer, check_name, severity, status, value, detail FROM dq_results WHERE run_id = ?", [last_id])
log = common.query("SELECT ticker, action, rows_written, detail FROM load_log WHERE run_id = ?", [last_id])

through = pd.to_datetime(meta.get("data_through")) if meta.get("data_through") else None
age = (pd.Timestamp.today().normalize() - through).days if through is not None else None
ICON = {"PASS": "✅ Pass", "WARN": "⚠️ Warning", "FAIL": "❌ Fail"}

status = meta.get("last_status", "unknown")
c = st.columns(4)
c[0].metric("Latest run", "✅ Passed" if status == "ok" else "❌ Failed",
            help="Whether the last pipeline run passed every blocking data-quality check.")
c[1].metric("Data through", str(through.date()) if through is not None else "n/a")
c[2].metric("Data age", f"{age} day(s)" if age is not None else "n/a",
            help="Calendar days since the latest trading day in the database. Weekends add 1-3 days.")
c[3].metric("Source", "Synthetic demo" if meta["is_demo"] else "Yahoo Finance")
if meta.get("last_success_at"):
    st.caption(f"Last successful run: {meta['last_success_at']} UTC. Next scheduled run: every weekday after the US market closes.")

# ---- architecture -------------------------------------------------------------------
st.subheader("How the data flows")
st.graphviz_chart("""
digraph G {
  rankdir=LR; bgcolor="transparent";
  node [shape=box, style="rounded,filled", fillcolor="#191919", color="#474747", fontcolor="#efefef", fontname="Helvetica", fontsize=11, margin="0.15,0.08"];
  edge [color="#9c9c9c", arrowsize=0.7];
  src [label="Yahoo Finance\\n(yfinance)"];
  load [label="Incremental load\\nnew days only"];
  raw [label="DuckDB\\nraw_prices", fillcolor="#0e3d7e", color="#338ced"];
  sql [label="SQL transforms\\nreturns, averages, volatility,\\ndrawdown, beta, breadth"];
  py [label="Python indicators\\nRSI, MACD, Bollinger"];
  gate [label="Data-quality gate\\n(blocks bad data)", fillcolor="#4a2410", color="#e76624"];
  pub [label="Publish\\nGitHub Release"];
  app [label="This dashboard"];
  src -> load -> raw -> sql -> gate; raw -> py -> gate; gate -> pub -> app;
}
""", width="stretch")
st.caption("A split or dividend rewrites a stock's past adjusted prices, so when that's detected the pipeline "
           "re-downloads that stock's full history instead of appending.")

# ---- quality checks -------------------------------------------------------------------
st.subheader("Data-quality checks (latest run)")
if dq.empty:
    st.info("No quality results stored yet.")
else:
    s = dq["status"].value_counts()
    q = st.columns(3)
    q[0].metric("Passed", int(s.get("PASS", 0)))
    q[1].metric("Warnings", int(s.get("WARN", 0)), help="Worth a look, but they don't block publishing.")
    q[2].metric("Failures", int(s.get("FAIL", 0)), help="Any failure blocks publishing, so the previous good data stays live.")
    t = dq.assign(status=dq["status"].map(ICON), severity=dq["severity"].map({"error": "Blocks publishing", "warn": "Warning only"}),
                  check_name=dq["check_name"].str.replace("_", " ").str.capitalize().str.replace("Ohlc", "OHLC").str.replace("Rsi", "RSI"))
    t = t.rename(columns={"layer": "Layer", "check_name": "Check", "severity": "If it fails", "status": "Result",
                          "value": "Value", "detail": "What it checks"})
    st.dataframe(t[["Result", "Check", "Layer", "If it fails", "Value", "What it checks"]], hide_index=True, width="stretch",
                 height=min(60 + 35 * len(t), 700))

# ---- load log -----------------------------------------------------------------------------
st.subheader("What the latest load did")
if log.empty:
    st.info("No load log stored yet.")
else:
    counts = log["action"].value_counts().rename_axis("Action").reset_index(name="Tickers")
    meaning = {"new": "First load: full history", "incremental": "Only new days fetched", "up_to_date": "Nothing new to fetch",
               "full_refresh": "Split/dividend detected: history re-downloaded", "failed": "Source returned nothing"}
    counts["Meaning"] = counts["Action"].map(meaning)
    l, r = st.columns([2, 3], gap="large")
    l.dataframe(counts, hide_index=True, width="stretch")
    notable = log[log["action"].isin(["full_refresh", "failed"])]
    if notable.empty:
        r.success("No splits, dividend restatements or failed downloads in this run.")
    else:
        r.dataframe(notable.rename(columns=str.capitalize), hide_index=True, width="stretch")

# ---- history ---------------------------------------------------------------------------
st.subheader("Run history")
h = runs.assign(started_at=runs["started_at"].dt.strftime("%Y-%m-%d %H:%M"), data_through=pd.to_datetime(runs["data_through"]).dt.strftime("%Y-%m-%d"), status=runs["status"].map({"ok": "✅ ok", "failed": "❌ failed"}))
st.dataframe(h[["started_at", "status", "source", "data_through", "tickers_loaded", "rows_written", "detail"]].rename(
    columns={"started_at": "Started (UTC)", "status": "Status", "source": "Source", "data_through": "Data through",
             "tickers_loaded": "Tickers", "rows_written": "Rows written", "detail": "Summary"}),
    hide_index=True, width="stretch")

with st.expander("Database contents"):
    tables = ["raw_prices", "prices_adj", "daily_returns", "price_features", "rolling_beta", "indicators",
              "stock_snapshot", "sector_performance", "market_breadth", "monthly_returns"]
    counts = [common.query(f"SELECT COUNT(*) AS n FROM {t}")["n"].iloc[0] for t in tables]
    st.dataframe(pd.DataFrame({"Table": tables, "Rows": counts}), hide_index=True, width="stretch")
