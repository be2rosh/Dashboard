"""Reporting filters and Excel export helpers for RevenueOS."""
from __future__ import annotations

from io import BytesIO
import re

import pandas as pd


def apply_column_filter(frame: pd.DataFrame, column: str, selected: str | None) -> pd.DataFrame:
    """Return rows matching one categorical selection; All/blank leaves rows unchanged."""
    result = frame.copy()
    if selected is None or str(selected).strip() in ("", "All"):
        return result
    if column not in result.columns or result.empty:
        return result
    values = result[column].astype("string").fillna("").str.strip()
    return result.loc[values == str(selected).strip()].copy()


def build_excel_workbook(sheets: dict[str, pd.DataFrame]) -> bytes:
    """Create a multi-sheet Excel workbook from filtered reporting frames."""
    if not sheets:
        raise ValueError("At least one report sheet is required.")

    buffer = BytesIO()
    used_names: set[str] = set()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for requested_name, frame in sheets.items():
            safe_name = re.sub(r"[\\/*?:\[\]]", " ", str(requested_name)).strip() or "Report"
            safe_name = safe_name[:31]
            base_name = safe_name
            suffix = 1
            while safe_name.casefold() in used_names:
                suffix_text = f"_{suffix}"
                safe_name = f"{base_name[:31 - len(suffix_text)]}{suffix_text}"
                suffix += 1
            used_names.add(safe_name.casefold())
            (frame if isinstance(frame, pd.DataFrame) else pd.DataFrame(frame)).to_excel(
                writer, sheet_name=safe_name, index=False
            )
    buffer.seek(0)
    return buffer.getvalue()
