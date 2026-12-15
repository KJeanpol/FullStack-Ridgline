from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.quote_processing import process_draft_pricing_and_stock
from app.reporting_db import ExportMetadata, ReportingDB
from app.stock_client import StockResult

PROCESSING_TIME = datetime(2026, 10, 12, 9, 30, 0, tzinfo=timezone(timedelta(hours=-5)))


class FixedClockForTest:
    def __init__(self, when: datetime):
        self._when = when

    def now(self) -> datetime:
        return self._when


class FakeStockClient:
    """Test double: returns a pre-canned StockResult per part number."""

    def __init__(self, results: dict[str, StockResult]):
        self._results = results

    def get_stock(self, part_number: str) -> StockResult:
        return self._results[part_number]


def _fresh_stock(part_number: str, **warehouses: int) -> StockResult:
    return StockResult(
        part_number=part_number,
        found=True,
        warehouses=warehouses,
        as_of=PROCESSING_TIME - timedelta(hours=1),
        unavailable=False,
        retries_used=0,
    )


def _draft(draft_id, customer_id, discount_pct, lines, draft_overrides=None):
    d = {
        "draft_id": draft_id,
        "rfq_id": draft_id.replace("DQ", "RFQ"),
        "customer_id": customer_id,
        "created_at": "2026-10-12T08:00:00-05:00",
        "prepared_by": "S01",
        "proposed_discount_pct": discount_pct,
        "lines": lines,
    }
    if draft_overrides:
        d.update(draft_overrides)
    return d


def _line(line, part_number, quantity, unit="EA", confidence=0.97):
    return {
        "line": line,
        "part_number": part_number,
        "description": "desc",
        "quantity": quantity,
        "unit": unit,
        "extraction_confidence": confidence,
    }


def test_line_net_applies_discount(real_db, processing_clock):
    # Arrange: RL104165 list price 9.30, no contract for C1002, 10% discount.
    draft = _draft("DQ-X1", "C1002", 10, [_line(1, "RL104165", 2)])
    stock = FakeStockClient({"RL104165": _fresh_stock("RL104165", DAL=100)})

    # Act
    result = process_draft_pricing_and_stock(draft, real_db, stock, processing_clock)

    # Assert: 9.30 * 2 * 0.90 = 16.74
    assert result.lines[0].line_net == Decimal("9.30") * 2 * Decimal("0.90")
    assert result.lines[0].line_net == Decimal("16.740")


def test_effective_discount_multiline_and_no_stock_flags(real_db, processing_clock):
    # Arrange: two lines, both list price, both well stocked and fresh.
    draft = _draft(
        "DQ-X2",
        "C1002",
        0,
        [_line(1, "RL104165", 10), _line(2, "RL134671", 10)],
    )
    stock = FakeStockClient(
        {
            "RL104165": _fresh_stock("RL104165", DAL=100),
            "RL134671": _fresh_stock("RL134671", DAL=100),
        }
    )

    # Act
    result = process_draft_pricing_and_stock(draft, real_db, stock, processing_clock)

    # Assert: 0% proposed discount, list price used everywhere ->
    # net_total == list_total -> effective discount is 0%.
    assert result.raw_net_total == result.raw_list_total
    assert result.raw_effective_discount_pct == Decimal("0")
    assert result.flags == []


def test_stock_not_found_flagged(real_db, processing_clock):
    # Arrange: RL120374 is absent from the stock fixture (sample DQ-24103 case).
    draft = _draft("DQ-X3", "C1007", 0, [_line(1, "RL120374", 1)])
    stock = FakeStockClient(
        {
            "RL120374": StockResult(
                part_number="RL120374",
                found=False,
                warehouses=None,
                as_of=None,
                unavailable=False,
                retries_used=0,
                error="not_found",
            )
        }
    )

    # Act
    result = process_draft_pricing_and_stock(draft, real_db, stock, processing_clock)

    # Assert
    assert len(result.flags) == 1
    assert result.flags[0].line == 1
    assert "not found" in result.flags[0].reason


def test_stock_stale_flagged(real_db, processing_clock):
    # Arrange: as_of 49.5h before processing time (sample RL107944 case).
    draft = _draft("DQ-X4", "C1005", 0, [_line(1, "RL107944", 1)])
    stale_as_of = PROCESSING_TIME - timedelta(hours=49, minutes=30)
    stock = FakeStockClient(
        {
            "RL107944": StockResult(
                part_number="RL107944",
                found=True,
                warehouses={"DAL": 92, "PHX": 101, "ATL": 33},
                as_of=stale_as_of,
                unavailable=False,
                retries_used=0,
            )
        }
    )

    # Act
    result = process_draft_pricing_and_stock(draft, real_db, stock, processing_clock)

    # Assert
    assert any("stale" in f.reason for f in result.flags)


@pytest.mark.parametrize(
    "warehouses,quantity,expected_phrase",
    [
        ({"DAL": 0, "PHX": 0, "ATL": 0}, 2, "out of stock in all warehouses"),
        ({"DAL": 3, "PHX": 0, "ATL": 0}, 10, "insufficient stock"),
    ],
)
def test_stock_shortfall_flagged(
    real_db, processing_clock, warehouses, quantity, expected_phrase
):
    # Arrange: REQ-P1-012 (partial shortfall) and REQ-P1-013 (zero everywhere)
    # share one mechanism (quantity > total_stock) but produce distinct
    # wording, so each parametrized case still asserts one behavior.
    draft = _draft("DQ-X5", "C1009", 0, [_line(1, "RL110322", quantity)])
    stock = FakeStockClient(
        {
            "RL110322": StockResult(
                part_number="RL110322",
                found=True,
                warehouses=warehouses,
                as_of=PROCESSING_TIME - timedelta(hours=1),
                unavailable=False,
                retries_used=0,
            )
        }
    )

    # Act
    result = process_draft_pricing_and_stock(draft, real_db, stock, processing_clock)

    # Assert
    assert any(expected_phrase in f.reason for f in result.flags)


def test_stale_export_flags_whole_quote(real_db, processing_clock):
    # Arrange: an export_metadata more than 36h before the processing time.
    stale_export = ExportMetadata(
        source="test",
        exported_at=PROCESSING_TIME - timedelta(hours=40),
        tables=[],
        note="test",
    )
    stale_db = ReportingDB(
        real_db._products,
        real_db._customers,
        real_db._contract_prices,
        real_db._approvers,
        stale_export,
    )
    draft = _draft("DQ-X6", "C1002", 0, [_line(1, "RL104165", 1)])
    stock = FakeStockClient({"RL104165": _fresh_stock("RL104165", DAL=100)})

    # Act
    result = process_draft_pricing_and_stock(draft, stale_db, stock, processing_clock)

    # Assert: a whole-quote flag (line is None), not tied to a specific line.
    whole_quote_flags = [f for f in result.flags if f.line is None]
    assert any("export" in f.reason for f in whole_quote_flags)
