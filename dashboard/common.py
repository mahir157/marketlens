"""Shared data access for every page.

Database resolution order:
  1. $MARKETLENS_DB, if that file exists
  2. data/marketlens.duckdb (a local pipeline run)
  3. the published database downloaded from the GitHub Release (cached for a few hours)
  4. an offline demo database generated on the spot, clearly labelled as demo data
"""

from __future__ import annotations

import logging
import os
import tempfile
import urllib.request
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

from marketlens import db
from marketlens.config import ROOT, data_url, db_path

log = logging.getLogger(__name__)
DOWNLOAD_PATH = ROOT / "data" / "downloaded.duckdb"
DEMO_PATH = Path(tempfile.gettempdir()) / "marketlens_demo.duckdb"
CACHE_SECONDS = 3 * 3600


def _usable(path: Path) -> bool:
    try:
        con = duckdb.connect(str(path), read_only=True)
        try:
            con.execute("SELECT 1 FROM stock_snapshot LIMIT 1")
            return True
        finally:
            con.close()
    except Exception:                                   # noqa: BLE001
        return False


def _download() -> Path | None:
    try:
        DOWNLOAD_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = DOWNLOAD_PATH.with_suffix(".tmp")
        req = urllib.request.Request(data_url(), headers={"User-Agent": "marketlens-dashboard"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as fh:
            while chunk := resp.read(1 << 20):
                fh.write(chunk)
        if not _usable(tmp):
            tmp.unlink(missing_ok=True)
            return None
        os.replace(tmp, DOWNLOAD_PATH)
        return DOWNLOAD_PATH
    except Exception as exc:                            # noqa: BLE001
        log.warning("Could not download published database: %s", exc)
        return None


def _build_demo() -> Path:
    from marketlens.pipeline import run_pipeline
    if not (DEMO_PATH.exists() and _usable(DEMO_PATH)):
        DEMO_PATH.unlink(missing_ok=True)
        run_pipeline(DEMO_PATH, demo=True)
    return DEMO_PATH


@st.cache_resource(ttl=CACHE_SECONDS, show_spinner="Loading market data...")
def _connection() -> tuple[duckdb.DuckDBPyConnection, str, str]:
    """(connection, path, origin). Origin is local | published | demo."""
    env = os.environ.get("MARKETLENS_DB")
    candidates = [(Path(env), "local")] if env else []
    candidates.append((db_path(), "local"))
    for path, origin in candidates:
        if path.exists() and _usable(path):
            return duckdb.connect(str(path), read_only=True), str(path), origin
    got = _download()
    if got:
        return duckdb.connect(str(got), read_only=True), str(got), "published"
    path = _build_demo()
    return duckdb.connect(str(path), read_only=True), str(path), "demo"


def info() -> dict:
    con, path, origin = _connection()
    meta = db.get_meta(con.cursor())
    meta["origin"] = origin
    meta["path"] = path
    meta["is_demo"] = meta.get("source") == "demo"
    return meta


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def _cached_query(sql: str, params: tuple, token: str) -> pd.DataFrame:
    con, _, _ = _connection()
    return con.cursor().execute(sql, list(params)).df()


def query(sql: str, params: tuple | list = ()) -> pd.DataFrame:
    """Run a read-only query. Cached per database build."""
    meta = info()
    token = f"{meta.get('last_run_id', '')}|{meta['path']}"
    return _cached_query(sql, tuple(params), token)


def banner() -> None:
    meta = info()
    if meta["is_demo"]:
        st.warning("**Demo data.** These prices are synthetic (generated offline) so the app works without "
                   "internet. The live pipeline replaces them with real daily market data.", icon="🧪")
    else:
        through = meta.get("data_through", "?")
        st.caption(f"Daily end-of-day prices from Yahoo Finance, through **{through}**. "
                   f"Updated every weekday after the US market closes. Not investment advice.")


def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    st.markdown(f"<div class='ml-note'>{subtitle}</div>", unsafe_allow_html=True)
    banner()


# ---- formatting -------------------------------------------------------------
def pct(x, digits: int = 1, signed: bool = True) -> str:
    if x is None or pd.isna(x):
        return "n/a"
    return f"{x * 100:+.{digits}f}%" if signed else f"{x * 100:.{digits}f}%"


def num(x, digits: int = 2) -> str:
    return "n/a" if x is None or pd.isna(x) else f"{x:,.{digits}f}"


def money(x) -> str:
    if x is None or pd.isna(x):
        return "n/a"
    for div, suffix in ((1e9, "B"), (1e6, "M")):
        if abs(x) >= div:
            return f"${x / div:,.1f}{suffix}"
    return f"${x:,.0f}"


def ticker_options() -> pd.DataFrame:
    return query("SELECT ticker, name, sector FROM stock_snapshot ORDER BY is_benchmark DESC, ticker")
