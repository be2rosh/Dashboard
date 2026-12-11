"""Defensive numeric helpers used by the dashboard."""
import math


def safe_div(numerator, denominator):
    try:
        top = float(numerator)
        bottom = float(denominator)
    except (TypeError, ValueError):
        return 0
    if not math.isfinite(top) or not math.isfinite(bottom) or bottom == 0:
        return 0
    return top / bottom


def pct_change(current, previous):
    try:
        current_value = float(current)
        previous_value = float(previous)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(current_value) or not math.isfinite(previous_value) or previous_value == 0:
        return None
    return ((current_value - previous_value) / abs(previous_value)) * 100


def money(value):
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return "—"
    if not math.isfinite(amount):
        return "—"
    return f"₹{amount:,.0f}"
