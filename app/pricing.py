"""Single job: resolve a line's unit price (contract vs list), per rules 3-4."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional

from app.reporting_db import ReportingDB


@dataclass(frozen=True)
class PriceResolution:
    unit_price: Decimal
    source: str  # "contract" or "list"
    expired_contract_price: Optional[Decimal] = None
    expired_contract_valid_to: Optional[date] = None


def resolve_unit_price(
    db: ReportingDB, customer_id: str, part_number: str, today: date
) -> PriceResolution:
    """REQ-P1-001 / REQ-P1-002 / REQ-P1-003.

    Use the contract price when a row exists and covers `today`. If a
    contract row exists but is expired, use list price while still
    recording what the expired contract price was (per the client's
    instruction: calculate and mark it, but don't use it).
    """
    product = db.get_product(part_number)
    if product is None:
        raise KeyError(f"unknown part_number: {part_number}")

    rows = db.contract_prices_for(customer_id, part_number)
    active = [r for r in rows if r.covers(today)]
    if active:
        return PriceResolution(unit_price=active[0].contract_price, source="contract")

    expired = [r for r in rows if r.valid_to < today]
    if expired:
        most_recent_expired = max(expired, key=lambda r: r.valid_to)
        return PriceResolution(
            unit_price=product.list_price,
            source="list",
            expired_contract_price=most_recent_expired.contract_price,
            expired_contract_valid_to=most_recent_expired.valid_to,
        )

    return PriceResolution(unit_price=product.list_price, source="list")
