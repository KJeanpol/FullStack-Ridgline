"""Single job: talk to the Ridgeline stock API, reliably.

Stock API calls must retry (REQ-P1-008/009/010/012/013, Part 3 reliability).
On exhausted retries the caller gets StockResult(unavailable=True) rather
than a blocked call or a guessed value - the caller decides what flag to
raise from there.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

import httpx


@dataclass(frozen=True)
class StockResult:
    part_number: str
    found: bool
    warehouses: Optional[dict[str, int]]
    as_of: Optional[datetime]
    unavailable: bool  # True = retries exhausted, no data to trust
    retries_used: int
    error: Optional[str] = None

    @property
    def total_stock(self) -> int:
        if not self.warehouses:
            return 0
        return sum(self.warehouses.values())


class StockClient:
    """Thin httpx-based client with timeout + exponential backoff retry.

    `transport` lets tests point at an in-process ASGI/WSGI-less stub via
    httpx.MockTransport instead of a real socket. `sleep` is injected so
    tests don't actually wait out the backoff delays.
    """

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 2.0,
        max_retries: int = 3,
        backoff_base_seconds: float = 0.2,
        transport: Optional[httpx.BaseTransport] = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._backoff_base = backoff_base_seconds
        self._sleep = sleep
        self._client = httpx.Client(
            base_url=self._base_url, timeout=timeout_seconds, transport=transport
        )

    def close(self) -> None:
        self._client.close()

    def get_stock(self, part_number: str) -> StockResult:
        attempt = 0
        while True:
            try:
                response = self._client.get(f"/v1/stock/{part_number}")
            except httpx.TransportError:
                if attempt >= self._max_retries:
                    return StockResult(
                        part_number=part_number,
                        found=False,
                        warehouses=None,
                        as_of=None,
                        unavailable=True,
                        retries_used=attempt,
                        error="stock_unavailable",
                    )
                self._sleep(self._backoff_base * (2**attempt))
                attempt += 1
                continue

            if response.status_code == 200:
                body = response.json()
                return StockResult(
                    part_number=part_number,
                    found=True,
                    warehouses=dict(body["warehouses"]),
                    as_of=datetime.fromisoformat(body["as_of"]),
                    unavailable=False,
                    retries_used=attempt,
                )
            if response.status_code == 404:
                return StockResult(
                    part_number=part_number,
                    found=False,
                    warehouses=None,
                    as_of=None,
                    unavailable=False,
                    retries_used=attempt,
                    error="not_found",
                )
            if response.status_code == 503:
                if attempt >= self._max_retries:
                    return StockResult(
                        part_number=part_number,
                        found=False,
                        warehouses=None,
                        as_of=None,
                        unavailable=True,
                        retries_used=attempt,
                        error="stock_unavailable",
                    )
                self._sleep(self._backoff_base * (2**attempt))
                attempt += 1
                continue

            # Any other unexpected status: treat as unavailable, don't guess.
            return StockResult(
                part_number=part_number,
                found=False,
                warehouses=None,
                as_of=None,
                unavailable=True,
                retries_used=attempt,
                error=f"unexpected_status_{response.status_code}",
            )
