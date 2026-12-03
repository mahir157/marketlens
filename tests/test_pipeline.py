import duckdb
import pandas as pd
import pytest

from marketlens import db
from marketlens.__main__ import main
from marketlens.pipeline import EXIT_DQ_FAILED, EXIT_ERROR, EXIT_OK, run_pipeline
from marketlens.sources import DemoSource

from .conftest import TODAY
from .helpers import EmptySource, SpikeSource


def test_demo_pipeline_end_to_end(tmp_path):
    out = run_pipeline(tmp_path / "t.duckdb", demo=True, small=True, today=TODAY)
    assert out.exit_code == EXIT_OK and out.status == "ok"
    con = duckdb.connect(str(tmp_path / "t.duckdb"), read_only=True)
    meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
    assert meta["last_status"] == "ok" and meta["source"] == "demo" and "last_success_at" in meta
    assert con.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0] == 1
    assert con.execute("SELECT COUNT(*) FROM dq_results").fetchone()[0] > 10
    assert con.execute("SELECT COUNT(*) FROM load_log").fetchone()[0] == 23


def test_second_run_is_incremental(tmp_path):
    f = tmp_path / "t.duckdb"
    run_pipeline(f, demo=True, small=True, today=TODAY)
    out = run_pipeline(f, demo=True, small=True, today=TODAY)
    assert out.exit_code == EXIT_OK and len(out.load.up_to_date) == 23 and not out.load.new


def test_bad_data_blocks_publishing(tmp_path, universe):
    src = SpikeSource(DemoSource(universe, today=TODAY), "AAPL", on_date=pd.Timestamp(TODAY) - pd.Timedelta(days=30))
    out = run_pipeline(tmp_path / "t.duckdb", small=True, today=TODAY, source=src)
    assert out.exit_code == EXIT_DQ_FAILED and out.status == "failed"
    con = duckdb.connect(str(tmp_path / "t.duckdb"), read_only=True)
    meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
    assert meta["last_status"] == "failed" and "last_success_at" not in meta


def test_empty_source_with_empty_db_is_an_error(tmp_path):
    out = run_pipeline(tmp_path / "t.duckdb", small=True, today=TODAY, source=EmptySource())
    assert out.exit_code == EXIT_ERROR and "no price data" in out.message


def test_switching_between_demo_and_real_never_mixes_data(tmp_path, universe):
    f = tmp_path / "t.duckdb"
    run_pipeline(f, demo=True, small=True, today=TODAY)
    # a "live" run with a source that returns nothing must not silently reuse the demo prices
    out = run_pipeline(f, small=True, today=TODAY, source=EmptySource())
    assert out.exit_code == EXIT_ERROR


def test_cli_exit_codes_and_status(tmp_path, capsys):
    f = str(tmp_path / "cli.duckdb")
    assert main(["run", "--demo", "--small", "--db", f]) == 0
    assert main(["status", "--db", f]) == 0
    assert "demo" in capsys.readouterr().out
    assert main(["status", "--db", str(tmp_path / "nope.duckdb")]) == 2
