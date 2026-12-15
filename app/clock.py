"""Single job: provide "now" to the rest of the app.

Nothing outside this module calls datetime.now()/datetime.utcnow() directly
(per product.md steering). This lets tests and the sample-data demo pin time
to a fixed instant, and lets production use the real clock, without any
other module caring which one is in play.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        ...


class SystemClock:
    """Production clock: wall-clock time, timezone-aware (UTC)."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class FixedClock:
    """Test/demo clock: always returns the same instant."""

    def __init__(self, fixed: datetime):
        if fixed.tzinfo is None:
            raise ValueError("FixedClock requires a timezone-aware datetime")
        self._fixed = fixed

    def now(self) -> datetime:
        return self._fixed


def clock_from_settings(processing_time: str | None) -> Clock:
    """Build the Clock the app should use for a given Settings.processing_time.

    `processing_time` is an ISO 8601 string (e.g. the challenge's fixed demo
    instant) or None. None means "use the real system clock" (production).
    """
    if processing_time is None:
        return SystemClock()
    return FixedClock(datetime.fromisoformat(processing_time))
