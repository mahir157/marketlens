"""Command line: `python -m marketlens run` / `python -m marketlens status`."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__, db
from .config import HISTORY_YEARS, db_path
from .pipeline import EXIT_OK, run_pipeline


def _cmd_run(args: argparse.Namespace) -> int:
    outcome = run_pipeline(args.db, demo=args.demo, small=args.small, years=args.years,
                           full_refresh=args.full_refresh)
    print()
    if outcome.load:
        print(f"Load     : {outcome.load.summary()}")
        for ticker, action, _rows, detail in outcome.load.events:
            if action in ("full_refresh", "failed"):
                print(f"           {action:<12} {ticker:<6} {detail}")
    if outcome.quality:
        print(f"Quality  : {outcome.quality.summary()}")
        for r in outcome.quality.results:
            if r.status != "PASS":
                print(f"           {r.status:<5} {r.name}: {r.detail}")
    if outcome.data_through:
        print(f"Data     : {outcome.source}, through {outcome.data_through}")
    if outcome.exit_code == EXIT_OK:
        print("Result   : OK - safe to publish")
    else:
        print(f"Result   : FAILED - do not publish ({outcome.message})")
    return outcome.exit_code


def _cmd_status(args: argparse.Namespace) -> int:
    path = Path(args.db) if args.db else db_path()
    if not path.exists():
        print(f"No database at {path}. Run `python -m marketlens run --demo` first.")
        return 2
    con = db.connect(path, read_only=True)
    try:
        meta = db.get_meta(con)
        for key in ("source", "data_through", "last_status", "last_run_at", "last_success_at", "last_message"):
            print(f"{key:<16}: {meta.get(key, '-')}")
        n = con.execute("SELECT COUNT(DISTINCT ticker) FROM raw_prices").fetchone()[0]
        rows = con.execute("SELECT COUNT(*) FROM raw_prices").fetchone()[0]
        print(f"{'tickers / rows':<16}: {n} / {rows:,}")
    finally:
        con.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="marketlens", description="MarketLens ETL pipeline")
    parser.add_argument("--version", action="version", version=f"marketlens {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="load prices, rebuild tables, run data-quality checks")
    run.add_argument("--demo", action="store_true", help="use offline synthetic data (no internet needed)")
    run.add_argument("--small", action="store_true", help="22 tickers instead of 101 (fast, for testing)")
    run.add_argument("--db", help="database file (default: data/marketlens.duckdb or $MARKETLENS_DB)")
    run.add_argument("--years", type=int, default=HISTORY_YEARS, help="history depth for first loads")
    run.add_argument("--full-refresh", action="store_true", help="re-download every ticker's full history")
    run.set_defaults(func=_cmd_run)

    status = sub.add_parser("status", help="show the state of the last run")
    status.add_argument("--db", help="database file")
    status.set_defaults(func=_cmd_status)

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s",
                        datefmt="%H:%M:%S", stream=sys.stderr)
    logging.getLogger("yfinance").setLevel(logging.ERROR)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
