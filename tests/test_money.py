from decimal import Decimal

from app.money import to_money, to_percent


def test_money_rounding_half_up():
    # Arrange: a value exactly on the .xx5 boundary, where ROUND_HALF_UP and
    # banker's rounding (ROUND_HALF_EVEN, Python's float default) disagree.
    value = Decimal("12.345")

    # Act
    rounded_money = to_money(value)
    rounded_percent = to_percent(Decimal("17.505"))

    # Assert: ROUND_HALF_UP always rounds the .5 case away from zero.
    assert rounded_money == Decimal("12.35")
    assert rounded_percent == Decimal("17.51")
