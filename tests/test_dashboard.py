"""Smoke tests: every dashboard page renders against a demo database without raising."""
import pytest
from streamlit.testing.v1 import AppTest

from marketlens.config import ROOT
from marketlens.pipeline import run_pipeline

from .conftest import TODAY

PAGES = ["overview", "deep_dive", "screener", "pipeline_status"]


@pytest.fixture(scope="module")
def db_file(tmp_path_factory):
    f = tmp_path_factory.mktemp("dash") / "demo.duckdb"
    assert run_pipeline(f, demo=True, today=TODAY).exit_code == 0
    return f


@pytest.fixture()
def app(db_file, monkeypatch):
    monkeypatch.setenv("MARKETLENS_DB", str(db_file))
    from dashboard import common
    common._connection.clear()
    common._cached_query.clear()
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=120)
    at.run()
    return at


def test_landing_page_renders(app):
    assert not app.exception
    assert any("Up / down" in m.label for m in app.metric)


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(app, page):
    app.switch_page(f"dashboard/views/{page}.py").run()
    assert not app.exception, [e.value for e in app.exception]


def test_deep_dive_changes_with_ticker(app):
    app.switch_page("dashboard/views/deep_dive.py").run()
    app.selectbox[0].select("JPM").run()
    assert not app.exception
    assert any("JPMorgan" in m.value for m in app.markdown)


def test_screener_filters_apply(app):
    app.switch_page("dashboard/views/screener.py").run()
    assert any("100** of 100" in m.value for m in app.markdown)
    app.text_input[0].input("apple").run()
    assert any("1** of 100" in m.value for m in app.markdown)


def test_untouched_screener_never_hides_stocks_even_with_extreme_values(db_file, tmp_path, monkeypatch):
    import shutil
    import duckdb
    from dashboard import common
    copy = tmp_path / "extreme.duckdb"
    shutil.copy(db_file, copy)
    con = duckdb.connect(str(copy))
    con.execute("UPDATE stock_snapshot SET beta_1y = -0.8 WHERE ticker IN (SELECT ticker FROM stock_snapshot LIMIT 30)")
    con.execute("UPDATE stock_snapshot SET vol_1y = 1.7, ret_1y = 4.5 WHERE ticker IN (SELECT ticker FROM stock_snapshot LIMIT 5)")
    con.close()
    monkeypatch.setenv("MARKETLENS_DB", str(copy))
    common._connection.clear()
    common._cached_query.clear()
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=120)
    at.run()
    at.switch_page("dashboard/views/screener.py").run()
    assert not at.exception
    assert any("100** of 100" in m.value for m in at.markdown)
