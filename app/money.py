"""Single job: the one money/percentage helper module (per product.md steering).

Rules:
- Parse any numeric input with Decimal(str(x)), never float.
- Round only at the edges: callers do full-precision Decimal math and call
  to_money()/to_percent() once, only when a value is about to be written to
  an output (JSON field, audit row, API response).
- Currency is USD throughout; this module has no currency parameter because
  the whole system only ever deals in USD.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Union

Numeric = Union[int, float, str, Decimal]

_MONEY_QUANT = Decimal("0.01")
_PERCENT_QUANT = Decimal("0.01")


def to_decimal(value: Numeric) -> Decimal:
    """Parse any numeric input as Decimal, never via float."""
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def to_money(value: Numeric) -> Decimal:
    """Round a USD amount to 2 decimals, ROUND_HALF_UP. Use only at output time."""
    return to_decimal(value).quantize(_MONEY_QUANT, rounding=ROUND_HALF_UP)


def to_percent(value: Numeric) -> Decimal:
    """Round a percentage (e.g. 17.5 means 17.5%) to 2 decimals, ROUND_HALF_UP."""
    return to_decimal(value).quantize(_PERCENT_QUANT, rounding=ROUND_HALF_UP)
