"""Single job: Phase 1 orchestration - pricing and stock for one draft quote.

Combines pricing.py (price resolution) and stock_client.py (stock lookup)
into per-line results and quote-level totals, and raises the pricing/stock
specialist review flags (rules 4, 9, 10). Confidence-based flags and
approval routing are Phase 2's job, not this module's.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

from app.clock import Clock
from app.money import to_decimal
from app.pricing import resolve_unit_price
from app.reporting_db import ReportingDB
from app.stock_client import StockClient, StockResult

STALE_STOCK_HOURS = 24
STALE_EXPORT_HOURS = 36


@dataclass(frozen=True)
class ReviewFlag:
    line: Optional[int]
    reason: str


@dataclass(frozen=True)
class LinePricingResult:
    line: int
    part_number: str
    quantity: int
    unit_price: Decimal
    price_source: str
    line_net: Decimal  # full precision: unit_price * qty * (1 - discount/100)
    list_line_total: Decimal  # full precision: list_price * qty, undiscounted
    stock: StockResult


@dataclass
class QuotePricingResult:
    draft_id: str
    lines: list[LinePricingResult]
    flags: list[ReviewFlag] = field(default_factory=list)

    @property
    def raw_net_total(self) -> Decimal:
        return sum((l.line_net for l in self.lines), Decimal("0"))

    @property
    def raw_list_total(self) -> Decimal:
        return sum((l.list_line_total for l in self.lines), Decimal("0"))

    @property
    def raw_effective_discount_pct(self) -> Decimal:
        """REQ-P1-006: 1 - (net_total / list_total), as a percentage."""
        list_total = self.raw_list_total
        if list_total == 0:
            return Decimal("0")
        return (Decimal("1") - (self.raw_net_total / list_total)) * Decimal("100")


def process_draft_pricing_and_stock(
    draft: dict, db: ReportingDB, stock_client: StockClient, clock: Clock
) -> QuotePricingResult:
    now = clock.now()
    today = now.date()
    customer_id = draft["customer_id"]
    proposed_discount_pct = to_decimal(draft["proposed_discount_pct"])
    discount_factor = Decimal("1") - (proposed_discount_pct / Decimal("100"))

    flags: list[ReviewFlag] = []

    export_age_hours = (now - db.export_metadata.exported_at).total_seconds() / 3600
    if export_age_hours > STALE_EXPORT_HOURS:
        flags.append(
            ReviewFlag(
                line=None,
                reason=(
                    f"reporting data export is {export_age_hours:.1f}h old "
                    f"(>{STALE_EXPORT_HOURS}h threshold); pricing must be confirmed"
                ),
            )
        )

    lines: list[LinePricingResult] = []
    for raw_line in draft["lines"]:
        line_no = raw_line["line"]
        part_number = raw_line["part_number"]
        quantity = raw_line["quantity"]

        price = resolve_unit_price(db, customer_id, part_number, today)
        if price.source == "list" and price.expired_contract_price is not None:
            flags.append(
                ReviewFlag(
                    line=line_no,
                    reason=(
                        f"contract price expired on {price.expired_contract_valid_to} "
                        f"(${price.expired_contract_price}); used list price "
                        f"${price.unit_price} instead"
                    ),
                )
            )

        stock = stock_client.get_stock(part_number)
        _append_stock_flags(flags, line_no, part_number, quantity, stock, now)

        product = db.get_product(part_number)
        line_net = price.unit_price * quantity * discount_factor
        list_line_total = product.list_price * quantity

        lines.append(
            LinePricingResult(
                line=line_no,
                part_number=part_number,
                quantity=quantity,
                unit_price=price.unit_price,
                price_source=price.source,
                line_net=line_net,
                list_line_total=list_line_total,
                stock=stock,
            )
        )

    return QuotePricingResult(draft_id=draft["draft_id"], lines=lines, flags=flags)


def _append_stock_flags(
    flags: list[ReviewFlag],
    line_no: int,
    part_number: str,
    quantity: int,
    stock: StockResult,
    now,
) -> None:
    if stock.unavailable:
        # Retries exhausted (REQ-P1 reliability): no data at all, so this
        # takes precedence over "not found" / "out of stock" below.
        flags.append(ReviewFlag(line=None, reason="stock unavailable after retries"))
        return

    if not stock.found:
        flags.append(
            ReviewFlag(line=line_no, reason=f"stock not found for part {part_number}")
        )
        return

    age_hours = (now - stock.as_of).total_seconds() / 3600
    if age_hours > STALE_STOCK_HOURS:
        flags.append(
            ReviewFlag(
                line=line_no,
                reason=f"stock reading stale ({age_hours:.1f}h old, as of {stock.as_of.isoformat()})",
            )
        )

    total = stock.total_stock
    if quantity > total:
        if total == 0:
            flags.append(
                ReviewFlag(
                    line=line_no,
                    reason=f"part {part_number} is out of stock in all warehouses",
                )
            )
        else:
            flags.append(
                ReviewFlag(
                    line=line_no,
                    reason=(
                        f"insufficient stock: requested {quantity}, only {total} "
                        f"available across warehouses"
                    ),
                )
            )
