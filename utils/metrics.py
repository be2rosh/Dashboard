def safe_div(numerator,denominator):
    return numerator/denominator if denominator else 0

def pct_change(current,previous):
    return ((current-previous)/abs(previous))*100 if previous else None

def money(value):
    return f"₹{value:,.0f}"
