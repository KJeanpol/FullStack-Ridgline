from datetime import date
from decimal import Decimal

from app.pricing import resolve_unit_price

TODAY = date(2026, 10, 12)


def test_contract_price_used_when_valid(real_db):
    # Arrange: C1001 has an active 2026 contract price for RL171482.
    # Act
    result = resolve_unit_price(real_db, "C1001", "RL171482", TODAY)
    # Assert
    assert result.source == "contract"
    assert result.unit_price == Decimal("7.56")
    assert result.expired_contract_price is None


def test_expired_contract_falls_back_to_list_and_is_recorded(real_db):
    # Arrange: C1003's contract price for RL171482 expired 2025-12-31.
    # Act
    result = resolve_unit_price(real_db, "C1003", "RL171482", TODAY)
    # Assert: list price used, but the expired contract is still recorded.
    assert result.source == "list"
    assert result.unit_price == Decimal("8.40")  # products.csv list_price
    assert result.expired_contract_price == Decimal("6.89")
    assert result.expired_contract_valid_to == date(2025, 12, 31)


def test_standard_tier_uses_list_price(real_db):
    # Arrange: C1002 (Desert Sun Plastics) is a "standard" tier customer with
    # no contract_prices.csv rows at all.
    # Act
    result = resolve_unit_price(real_db, "C1002", "RL104165", TODAY)
    # Assert
    assert result.source == "list"
    assert result.unit_price == Decimal("9.30")
    assert result.expired_contract_price is None
