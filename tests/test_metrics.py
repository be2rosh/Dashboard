import math

from utils.metrics import money, pct_change, safe_div


def test_safe_division():
    assert safe_div(10, 2) == 5
    assert safe_div(10, 0) == 0
    assert safe_div(10, None) == 0
    assert safe_div(10, math.nan) == 0


def test_percentage_change():
    assert pct_change(120, 100) == 20
    assert pct_change(80, 100) == -20
    assert pct_change(10, 0) is None


def test_money_formats_and_handles_invalid_values():
    assert money(1234.5) == "₹1,234"
    assert money(None) == "—"
    assert money(math.nan) == "—"
