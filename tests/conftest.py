from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

from app.clock import FixedClock
from app.reporting_db import ReportingDB

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORTING_DB_DIR = REPO_ROOT / "data-pack_platform" / "reporting_db"

# The challenge's fixed processing instant: Monday Oct 12 2026, 09:30 Central.
PROCESSING_TIME = datetime(2026, 10, 12, 9, 30, 0, tzinfo=timezone(timedelta(hours=-5)))


@pytest.fixture
def processing_clock() -> FixedClock:
    return FixedClock(PROCESSING_TIME)


@pytest.fixture
def real_db() -> ReportingDB:
    """The actual sample reporting_db snapshot, loaded read-only."""
    return ReportingDB.load(REPORTING_DB_DIR)
