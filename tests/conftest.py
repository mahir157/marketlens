import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from marketlens import db
from marketlens.sources import DemoSource, last_business_day
from marketlens.universe import small_universe

TODAY = last_business_day(date(2026, 12, 3))


@pytest.fixture(scope="session")
def universe():
    return small_universe(2)


@pytest.fixture()
def con(universe):
    c = db.connect(":memory:")
    db.init_schema(c)
    db.sync_universe(c, universe)
    yield c
    c.close()


@pytest.fixture()
def demo(universe):
    return DemoSource(universe, today=TODAY)
