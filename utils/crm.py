"""Sales CRM classification helpers."""
from __future__ import annotations

import pandas as pd

WON_STATUSES = {"won", "closed won", "closed-won", "closed_won"}
LOST_STATUSES = {"lost", "closed lost", "closed-lost", "closed_lost", "cancelled", "canceled"}


def classify_opportunity_status(status: object) -> str:
    """Map known closed statuses to Won/Lost; treat every other CRM stage as Open."""
    normalized = str(status or "").strip().casefold()
    if normalized in WON_STATUSES:
        return "Won"
    if normalized in LOST_STATUSES:
        return "Lost"
    return "Open"


def add_opportunity_outcome(sales: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with a normalized outcome bucket derived from the CRM status."""
    result = sales.copy()
    if "status" not in result.columns:
        result["opportunity_outcome"] = pd.Series(index=result.index, dtype="string")
    else:
        result["opportunity_outcome"] = result["status"].map(classify_opportunity_status)
    return result
