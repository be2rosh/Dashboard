"""Purchase order workbook import, validation, dispatch and PO lookup tests."""
from datetime import date
from io import BytesIO

import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from database.db import Base, PurchaseOrder, PurchaseOrderDispatch
from utils.purchase_orders import (
    create_purchase_order_dispatch_records,
    create_purchase_orders,
    normalize_dispatch_columns,
    normalize_purchase_order_columns,
    purchase_order_template,
    read_purchase_order_workbook,
    validate_dispatch_frame,
    validate_purchase_order_frame,
)


@pytest.fixture
def po_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _valid_po_frame():
    return pd.DataFrame({
        "Month": ["Dec 2026"],
        "PO Type": ["Regular"],
        "Channel": ["Retail"],
        "Region / National": ["North"],
        "RTMM": ["RTMM A"],
        "Brand": ["Brand X"],
        "Elements": ["Display"],
        "Activity Name": ["Store setup"],
        "Vendor Name": ["Vendor One"],
        "QTY": ["10"],
        "Total Amount w/o GST": ["10000"],
        "GST Amount": ["1800"],
        "GST rate": ["18%"],
        "Total Amount with GST": ["11800"],
        "Invoice No.": ["INV-01"],
        "Invoice Date": ["10/12/2026"],
        "Invoice Amount": ["11800"],
        "PO Number": ["PO-001"],
        "PO Date": ["01/12/2026"],
        "PO Validity": ["31/03/2027"],
        "PO Status": ["Open"],
        "Print for payment (Y/N)": ["Y"],
        "Remarks if Any": ["First line"],
        "Due Date": ["31/12/2026"],
        "Payment Status": ["Pending"],
    })


def test_normalize_purchase_order_headers_matches_requested_columns():
    normalized = normalize_purchase_order_columns(_valid_po_frame())
    assert {"po_number", "po_date", "vendor_name", "due_date", "payment_status"}.issubset(normalized.columns)


def test_repeated_due_date_and_payment_status_headers_keep_their_distinct_roles():
    frame = _valid_po_frame()
    frame["Due Date.1"] = ["47"]
    frame["Payment Status.1"] = [""]

    normalized = normalize_purchase_order_columns(frame)
    clean, errors = validate_purchase_order_frame(normalized)

    assert errors == []
    assert clean.iloc[0]["due_status"] == "31/12/2026"
    assert clean.iloc[0]["due_days"] == 47
    assert clean.iloc[0]["payment_status"] == "Pending"
    assert clean.iloc[0]["payment_status_detail"] == ""


def test_po_validation_parses_dates_and_normalizes_gst_percentage():
    normalized = normalize_purchase_order_columns(_valid_po_frame())
    clean, errors = validate_purchase_order_frame(normalized)

    assert errors == []
    assert clean.iloc[0]["po_date"] == date(2026, 12, 1)
    assert clean.iloc[0]["invoice_date"] == date(2026, 12, 10)
    assert clean.iloc[0]["due_date"] == date(2026, 12, 31)
    assert clean.iloc[0]["gst_rate"] == pytest.approx(0.18)
    assert clean.iloc[0]["total_amount_with_gst"] == 11800


def test_po_requires_po_number_vendor_and_po_date():
    frame = _valid_po_frame().drop(columns=["PO Number"])
    normalized = normalize_purchase_order_columns(frame)
    _clean, errors = validate_purchase_order_frame(normalized)

    assert any("PO Number" in error for error in errors)


def test_cancelled_po_with_blank_po_date_remains_valid_and_searchable():
    frame = _valid_po_frame()
    frame["PO Date"] = [None]
    frame["PO Status"] = ["Pending for SRN"]
    frame["Remarks if Any"] = ["Cancelled PO due to vendor changed"]

    normalized = normalize_purchase_order_columns(frame)
    clean, errors = validate_purchase_order_frame(normalized)

    assert errors == []
    assert clean.iloc[0]["po_number"] == "PO-001"
    assert clean.iloc[0]["po_date"] is None
    assert clean.iloc[0]["po_status"] == "Pending for SRN"


def test_purchase_order_rows_import_and_allow_repeated_po_numbers(po_session):
    first = _valid_po_frame()
    second = first.copy()
    second["Elements"] = ["Header"]
    second["QTY"] = ["2"]
    normalized = normalize_purchase_order_columns(pd.concat([first, second], ignore_index=True))
    clean, errors = validate_purchase_order_frame(normalized)

    assert errors == []
    assert create_purchase_orders(po_session, clean) == 2
    saved = po_session.scalars(
        select(PurchaseOrder).where(PurchaseOrder.po_number == "PO-001")
    ).all()
    assert len(saved) == 2
    assert saved[0].vendor_name == "Vendor One"
    assert saved[0].payment_status == "Pending"


def _asset_dispatch_frame():
    return pd.DataFrame(
        [
            [
                "Jan", 303453, 4300000810, 45672, 18500, "8200001",
                "Ardent Adworld Pvt. Ltd.", "INV-AS-1", 45686, 21830, "Done",
                8500174, "Shanti Logistics", 4300000826, 45687, 4200,
                "LOG-INV-1", 45691, 4956, 1, "Done", "Store branding",
                "Smart Bazaar V3S Mall", "DL", "V3S Mall Delhi",
            ]
        ],
        columns=[
            "Month", "Asset Code", "PO No", "PO Date", "PO Value", "Vendor Code",
            "Vendor Name", "Invoice No", "Invoice Date", "Invoice Amount", "Car FORM",
            "Logisitic Vendor Code", "Logisitic vendor", "Logisitc Vendor PO no",
            "PO Date.1", "PO Value.1", "Invoice No.1", "Invoice Date.1",
            "Invoice Amount.1", "QTY", "Car FORM.1", "Asset Name", "Store Name",
            "State", "Store Address",
        ],
    )


def test_asset_dispatch_duplicate_columns_map_to_asset_and_logistics_fields():
    normalized = normalize_dispatch_columns(_asset_dispatch_frame())
    clean, errors = validate_dispatch_frame(normalized)

    assert errors == []
    row = clean.iloc[0]
    assert row["po_number"] == "4300000810"
    assert row["logistics_po_number"] == "4300000826"
    assert row["po_value"] == 18500
    assert row["logistics_po_value"] == 4200
    assert row["asset_car_form_status"] == "Done"
    assert row["logistics_car_form_status"] == "Done"


def test_dispatch_rows_import_with_original_and_logistics_po_references(po_session):
    normalized = normalize_dispatch_columns(_asset_dispatch_frame())
    clean, errors = validate_dispatch_frame(normalized)

    assert errors == []
    assert create_purchase_order_dispatch_records(po_session, clean) == 1
    row = po_session.scalar(
        select(PurchaseOrderDispatch).where(
            PurchaseOrderDispatch.logistics_po_number == "4300000826"
        )
    )
    assert row.po_number == "4300000810"
    assert row.store_name == "Smart Bazaar V3S Mall"


def test_single_sheet_csv_or_excel_workbook_is_supported():
    buff = BytesIO()
    with pd.ExcelWriter(buff, engine="openpyxl") as writer:
        _valid_po_frame().to_excel(writer, sheet_name="PO Upload", index=False)
    buff.name = "po_upload.xlsx"
    loaded = read_purchase_order_workbook(buff)

    assert len(loaded["po_sheets"]) == 1
    assert loaded["dispatch_sheet"] is None


def test_purchase_order_template_includes_each_repeated_heading_once():
    template = purchase_order_template()
    labels = list(template.columns)

    assert labels.count("Due Date") == 1
    assert labels.count("Payment Status") == 1
    assert "Due Status" in labels
    assert "Due in Days" in labels
    assert "PO Number" in labels
    assert "Total Amount with GST" in labels


def test_excel_error_values_are_not_presented_as_po_status():
    frame = _valid_po_frame()
    frame["PO Status"] = ["#NAME?"]
    normalized = normalize_purchase_order_columns(frame)
    clean, errors = validate_purchase_order_frame(normalized)

    assert errors == []
    assert clean.iloc[0]["po_status"] == ""

def test_cpm_repeated_invoice_row_inherits_blank_vendor_and_po_date():
    frame = pd.DataFrame({
        "Month": ["Jan", None],
        "PO Type": ["Service PO", None],
        "Vendor Name": ["CPM", None],
        "PO Number": ["4800010048", "4800010048"],
        "PO Date": ["23/01/2025", None],
        "Invoice No.": ["INV-1", "INV-2"],
        "Invoice Date": ["24/01/2025", "24/02/2025"],
        "Invoice Amount": ["100", "200"],
    })
    normalized = normalize_purchase_order_columns(frame, source_sheet="CPM")
    clean, errors = validate_purchase_order_frame(normalized)

    assert errors == []
    assert clean["vendor_name"].tolist() == ["CPM", "CPM"]
    assert clean["po_date"].tolist() == [date(2025, 1, 23), date(2025, 1, 23)]
    assert clean["invoice_no"].tolist() == ["INV-1", "INV-2"]
    assert clean["invoice_amount"].tolist() == [100, 200]


def test_multi_sheet_cost_workbook_recognizes_po_cpm_and_dispatch_tabs():
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        _valid_po_frame().to_excel(writer, sheet_name="Purchase Order", index=False)
        _valid_po_frame().to_excel(writer, sheet_name="CPM", index=False)
        _asset_dispatch_frame().to_excel(
            writer, sheet_name="Assets PO dispatch Details", index=False
        )
        pd.DataFrame({"Unused": [1]}).to_excel(writer, sheet_name="Sheet17", index=False)
    buffer.name = "cost_sheet_and_dispatch.xlsx"

    workbook = read_purchase_order_workbook(buffer)

    assert [name for name, _frame in workbook["po_sheets"]] == ["Purchase Order", "CPM"]
    assert workbook["dispatch_sheet"][0] == "Assets PO dispatch Details"
    assert workbook["ignored_sheets"] == ["Sheet17"]


def test_cpm_invoice_row_inherits_po_date_for_same_po_number():
    frame = pd.DataFrame({
        "PO Number": ["4800010048", "4800010048"],
        "PO Date": ["23/01/2025", None],
        "Vendor Name": ["CPM", "CPM"],
        "Invoice No.": ["INV-1", "INV-2"],
        "Invoice Date": ["24/01/2025", "24/02/2025"],
    })
    normalized = normalize_purchase_order_columns(frame, source_sheet="CPM")
    clean, errors = validate_purchase_order_frame(normalized)

    assert errors == []
    assert clean["po_date"].tolist() == [date(2025, 1, 23), date(2025, 1, 23)]
    assert clean["invoice_no"].tolist() == ["INV-1", "INV-2"]
