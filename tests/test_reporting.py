from io import BytesIO

import pandas as pd
from openpyxl import load_workbook

from utils.reporting import apply_column_filter, build_excel_workbook


def test_apply_column_filter_returns_only_matching_rows():
    frame = pd.DataFrame({"owner": ["Asha", "Ravi", "Asha"], "revenue": [10, 20, 30]})

    result = apply_column_filter(frame, "owner", "Asha")

    assert result["revenue"].tolist() == [10, 30]
    assert len(frame) == 3


def test_apply_column_filter_all_or_missing_column_leaves_frame_unchanged():
    frame = pd.DataFrame({"owner": ["Asha", "Ravi"]})

    assert apply_column_filter(frame, "owner", "All").equals(frame)
    assert apply_column_filter(frame, "region", "North").equals(frame)


def test_excel_export_contains_all_named_sheets_and_rows():
    workbook_bytes = build_excel_workbook({
        "Sales": pd.DataFrame({"deal_id": ["D-1"], "revenue": [125]}),
        "Leads": pd.DataFrame({"lead_id": ["L-1"], "status": ["New"]}),
    })

    workbook = load_workbook(BytesIO(workbook_bytes), read_only=True)

    assert workbook.sheetnames == ["Sales", "Leads"]
    assert workbook["Sales"].max_row == 2
    assert workbook["Leads"].max_row == 2
