"""End-to-end pipeline: extract -> load -> transform -> quality gate."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from . import db
from .config import HISTORY_YEARS, db_path
from .load import LoadResult, load_prices, log_load
from .quality import QualityReport, run_quality_checks
from .sources import DemoSource, YFinanceSource, last_business_day
from .transform import run_transform
from .universe import UNIVERSE, all_tickers, small_universe

log = logging.getLogger(__name__)

EXIT_OK, EXIT_DQ_FAILED, EXIT_ERROR = 0, 1, 2


@dataclass
class PipelineOutcome:
    run_id: str
    status: str                       # ok | failed
    exit_code: int
    source: str
    data_through: date | None = None
    load: LoadResult | None = None
    quality: QualityReport | None = None
    message: str = ""


def run_pipeline(db_file: str | Path | None = None, *, demo: bool = False, small: bool = False,
                 years: int = HISTORY_YEARS, full_refresh: bool = False,
                 today: date | None = None, source=None) -> PipelineOutcome:
    """Run the whole pipeline against `db_file` and return what happened.

    exit_code: 0 = published-quality data, 1 = data-quality gate failed
    (do not publish), 2 = the run crashed.
    """
    db_file = Path(db_file) if db_file else db_path()
    universe = small_universe() if small else UNIVERSE
    source_name = "demo" if demo else "yfinance"
    today = today or date.today()
    if demo:
        today = last_business_day(today)
    if source is None:
        source = DemoSource(universe, today=today) if demo else YFinanceSource()

    run_id = f"{db.utcnow():%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:4]}"
    started = db.utcnow()
    con = db.connect(db_file)
    outcome = PipelineOutcome(run_id=run_id, status="failed", exit_code=EXIT_ERROR, source=source_name)
    try:
        db.init_schema(con)
        db.sync_universe(con, universe)

        # Never mix synthetic and real prices in one database.
        previous = db.get_meta(con).get("source")
        if previous and previous != source_name:
            log.warning("Database holds %s data but this run uses %s: starting from scratch.",
                        previous, source_name)
            con.execute("DELETE FROM raw_prices")

        log.info("Loading %d tickers from %s (today=%s)", len(all_tickers(universe)), source_name, today)
        outcome.load = load_prices(con, source, universe, today=today, history_years=years,
                                   full_refresh=full_refresh)
        log_load(con, run_id, outcome.load)
        log.info("Load: %s", outcome.load.summary())

        if con.execute("SELECT COUNT(*) FROM raw_prices").fetchone()[0] == 0:
            raise RuntimeError("no price data available (source returned nothing and the database is empty)")

        run_transform(con)

        outcome.quality = run_quality_checks(con, today=today, universe=universe)
        outcome.quality.persist(con, run_id)
        log.info("Quality: %s", outcome.quality.summary())

        outcome.data_through = con.execute("SELECT MAX(date) FROM raw_prices").fetchone()[0]
        ok = outcome.quality.passed
        outcome.status = "ok" if ok else "failed"
        outcome.exit_code = EXIT_OK if ok else EXIT_DQ_FAILED
        outcome.message = outcome.quality.summary()
        if not ok:
            outcome.message += ": " + "; ".join(f"{r.name} ({r.value})" for r in outcome.quality.failures)
    except Exception as exc:                                   # noqa: BLE001 - recorded, then reported
        log.exception("Pipeline crashed")
        outcome.status, outcome.exit_code, outcome.message = "failed", EXIT_ERROR, f"{type(exc).__name__}: {exc}"

    try:
        _record_run(con, outcome, started, len(all_tickers(universe)))
        con.execute("CHECKPOINT")
    finally:
        con.close()
    return outcome


def _record_run(con, outcome: PipelineOutcome, started, n_tickers: int) -> None:
    finished = db.utcnow()
    load = outcome.load
    con.execute("INSERT INTO pipeline_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        outcome.run_id, started, finished, outcome.status, outcome.source, outcome.data_through,
        n_tickers - len(load.failed) if load else 0, load.rows_written if load else 0,
        outcome.message[:500]])
    meta = {"source": outcome.source, "last_run_id": outcome.run_id, "last_run_at": finished,
            "last_status": outcome.status, "last_message": outcome.message[:500]}
    if outcome.data_through:
        meta["data_through"] = outcome.data_through
    if outcome.status == "ok":
        meta["last_success_at"] = finished
    db.set_meta(con, **meta)
