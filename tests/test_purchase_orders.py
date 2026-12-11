"""Purchase order upload, validation and persistence tests."""
from datetime import date

import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from database.db import Base, PurchaseOrder
from utils.purchase_orders import (
    PO_LABELS,
    create_purchase_orders,
    normalize_purchase_order_columns,
    purchase_order_template,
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
    assert set(PO_LABELS).issubset(normalized.columns)


def test_duplicate_due_date_and_payment_status_columns_are_consolidated():
    frame = _valid_po_frame()
    frame["Due Date.1"] = frame["Due Date"]
    frame["Payment Status.1"] = frame["Payment Status"]

    normalized = normalize_purchase_order_columns(frame)

    assert "due_date" in normalized.columns
    assert "payment_status" in normalized.columns
    assert sum(column == "due_date" for column in normalized.columns) == 1
    assert sum(column == "payment_status" for column in normalized.columns) == 1


def test_conflicting_duplicate_purchase_order_columns_are_rejected():
    frame = _valid_po_frame()
    frame["Due Date.1"] = ["30/12/2026"]

    with pytest.raises(ValueError, match="duplicate 'Due Date' columns"):
        normalize_purchase_order_columns(frame)


def test_purchase_order_validation_parses_dates_and_percentages():
    normalized = normalize_purchase_order_columns(_valid_po_frame())
    clean, errors = validate_purchase_order_frame(normalized)

    assert errors == []
    assert clean.iloc[0]["po_date"] == date(2026, 12, 1)
    assert clean.iloc[0]["invoice_date"] == date(2026, 12, 10)
    assert clean.iloc[0]["due_date"] == date(2026, 12, 31)
    assert clean.iloc[0]["gst_rate"] == 18
    assert clean.iloc[0]["total_amount_with_gst"] == 11800


def test_purchase_order_requires_po_number_vendor_and_po_date():
    frame = _valid_po_frame().drop(columns=["PO Number"])
    normalized = normalize_purchase_order_columns(frame)
    _clean, errors = validate_purchase_order_frame(normalized)

    assert any("PO Number" in error for error in errors)


def test_purchase_order_rows_import_and_allow_repeated_po_numbers(po_session):
    frame = _valid_po_frame()
    second = frame.copy()
    second["Elements"] = ["Header"]
    second["QTY"] = ["2"]
    import_frame, errors = validate_purchase_order_frame(
        normalize_purchase_order_columns(pd.concat([frame, second], ignore_index=True))
    )

    assert errors == []
    assert create_purchase_orders(po_session, import_frame) == 2
    saved = po_session.scalars(
        select(PurchaseOrder).where(PurchaseOrder.po_number == "PO-001")
    ).all()
    assert len(saved) == 2
    assert saved[0].vendor_name == "Vendor One"
    assert saved[0].print_for_payment == "Y"


def test_purchase_order_template_includes_each_repeated_heading_once():
    template = purchase_order_template()
    labels = list(template.columns)

    assert labels.count("Due Date") == 1
    assert labels.count("Payment Status") == 1
    assert "PO Number" in labels
    assert "Total Amount with GST" in labels
