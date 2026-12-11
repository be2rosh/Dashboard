"""Purchase order register import, normalization and validation."""
from __future__ import annotations

import math
import re

import pandas as pd

from database.db import PurchaseOrder


PO_COLUMNS = [
    "month",
    "po_type",
    "channel",
    "region_national",
    "rtmm",
    "brand",
    "elements",
    "activity_name",
    "vendor_name",
    "qty",
    "total_amount_wo_gst",
    "gst_amount",
    "gst_rate",
    "total_amount_with_gst",
    "invoice_no",
    "invoice_date",
    "invoice_amount",
    "po_number",
    "po_date",
    "po_validity",
    "po_status",
    "print_for_payment",
    "remarks",
    "due_date",
    "payment_status",
]

PO_LABELS = {
    "month": "Month",
    "po_type": "PO Type",
    "channel": "Channel",
    "region_national": "Region / National",
    "rtmm": "RTMM",
    "brand": "Brand",
    "elements": "Elements",
    "activity_name": "Activity Name",
    "vendor_name": "Vendor Name",
    "qty": "QTY",
    "total_amount_wo_gst": "Total Amount w/o GST",
    "gst_amount": "GST Amount",
    "gst_rate": "GST rate",
    "total_amount_with_gst": "Total Amount with GST",
    "invoice_no": "Invoice No.",
    "invoice_date": "Invoice Date",
    "invoice_amount": "Invoice Amount",
    "po_number": "PO Number",
    "po_date": "PO Date",
    "po_validity": "PO Validity",
    "po_status": "PO Status",
    "print_for_payment": "Print for payment (Y/N)",
    "remarks": "Remarks if Any",
    "due_date": "Due Date",
    "payment_status": "Payment Status",
}

ALIASES = {
    "month": {"month", "po_month"},
    "po_type": {"po_type", "purchase_order_type", "type_of_po"},
    "channel": {"channel"},
    "region_national": {"region_national", "region", "national_region"},
    "rtmm": {"rtmm"},
    "brand": {"brand"},
    "elements": {"elements", "element"},
    "activity_name": {"activity_name", "activity", "activity_description"},
    "vendor_name": {"vendor_name", "vendor", "supplier_name", "supplier"},
    "qty": {"qty", "quantity"},
    "total_amount_wo_gst": {
        "total_amount_wo_gst", "total_amount_w_o_gst",
        "total_amount_without_gst", "amount_without_gst",
    },
    "gst_amount": {"gst_amount", "tax_amount"},
    "gst_rate": {"gst_rate", "gst_percentage", "tax_rate"},
    "total_amount_with_gst": {
        "total_amount_with_gst", "total_amount_incl_gst", "amount_with_gst",
    },
    "invoice_no": {"invoice_no", "invoice_number", "invoice"},
    "invoice_date": {"invoice_date"},
    "invoice_amount": {"invoice_amount"},
    "po_number": {"po_number", "purchase_order_number", "po_no"},
    "po_date": {"po_date", "purchase_order_date"},
    "po_validity": {"po_validity", "validity", "valid_till", "validity_date"},
    "po_status": {"po_status", "purchase_order_status"},
    "print_for_payment": {
        "print_for_payment_y_n", "print_for_payment", "print_payment",
    },
    "remarks": {"remarks_if_any", "remarks", "remark", "comments"},
    "due_date": {"due_date", "payment_due_date"},
    "payment_status": {"payment_status", "payment_state"},
}

REQUIRED = ("po_number", "po_date", "vendor_name")
DATE_COLUMNS = ("invoice_date", "po_date", "due_date")
NUMERIC_COLUMNS = (
    "qty",
    "total_amount_wo_gst",
    "gst_amount",
    "gst_rate",
    "total_amount_with_gst",
    "invoice_amount",
)
STRING_COLUMNS = tuple(column for column in PO_COLUMNS if column not in DATE_COLUMNS and column not in NUMERIC_COLUMNS)


def _normalize_header(value: object) -> str:
    header = str(value or "").replace("\ufeff", "").strip().casefold()
    header = re.sub(r"[^a-z0-9]+", "_", header).strip("_")
    # pandas may suffix repeated Excel/CSV headers with .1, .2, etc.
    header = re.sub(r"_\d+$", "", header)
    return re.sub(r"_+", "_", header)


def normalize_purchase_order_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Map the supplied PO column labels and safely consolidate duplicate headers."""
    if not isinstance(frame, pd.DataFrame):
        raise ValueError("The purchase order upload is not a valid table.")

    lookup = {}
    for canonical, aliases in ALIASES.items():
        for alias in aliases | {canonical}:
            lookup[_normalize_header(alias)] = canonical

    grouped: dict[str, list[pd.Series]] = {}
    unknown = []
    for position, header in enumerate(frame.columns):
        normalized = _normalize_header(header)
        canonical = lookup.get(normalized)
        if canonical is None:
            unknown.append(str(header))
            continue
        grouped.setdefault(canonical, []).append(frame.iloc[:, position])

    normalized = pd.DataFrame(index=frame.index)
    for column in PO_COLUMNS:
        series_list = grouped.get(column, [])
        if not series_list:
            continue

        merged = series_list[0].copy()
        for additional in series_list[1:]:
            left = merged.astype("string").fillna("").str.strip()
            right = additional.astype("string").fillna("").str.strip()
            conflict = left.ne("") & right.ne("") & left.ne(right)
            if conflict.any():
                raise ValueError(
                    f"The uploaded file contains duplicate '{PO_LABELS[column]}' columns "
                    "with different values. Keep one column or reconcile the values first."
                )
            merged = merged.where(left.ne(""), additional)
        normalized[column] = merged

    # Preserve unrecognized columns so users can see them in the preview/export if useful.
    for position, header in enumerate(frame.columns):
        if str(header) in unknown:
            candidate = _normalize_header(header) or f"extra_column_{position + 1}"
            if candidate not in normalized.columns:
                normalized[candidate] = frame.iloc[:, position]

    return normalized


def validate_purchase_order_frame(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Validate the required PO identifiers/dates and normalize optional values."""
    if frame.empty:
        return frame.copy(), ["The uploaded file contains no data rows."]

    out = frame.copy()
    errors = []

    missing = [PO_LABELS[column] for column in REQUIRED if column not in out.columns]
    if missing:
        return out, [f"Missing required columns: {', '.join(missing)}."]

    for column in STRING_COLUMNS:
        if column in out.columns:
            out[column] = out[column].map(
                lambda value: value.strip() if isinstance(value, str) else value
            )

    for column in REQUIRED:
        values = out[column]
        blank = values.isna()
        if pd.api.types.is_object_dtype(values) or pd.api.types.is_string_dtype(values):
            blank = blank | values.astype("string").str.strip().eq("").fillna(False)
        if blank.any():
            errors.append(f"{PO_LABELS[column]} contains blank required values.")

    for column in DATE_COLUMNS:
        if column not in out.columns:
            out[column] = pd.NaT
            continue
        values = out[column]
        is_blank = values.isna()
        if pd.api.types.is_object_dtype(values) or pd.api.types.is_string_dtype(values):
            is_blank = is_blank | values.astype("string").str.strip().eq("").fillna(False)
        parsed = pd.to_datetime(values, errors="coerce", dayfirst=True, format="mixed")
        invalid = parsed.isna() & ~is_blank
        if column == "po_date":
            invalid = parsed.isna()
        if invalid.any():
            errors.append(f"{PO_LABELS[column]} contains invalid dates.")
        out[column] = parsed.dt.date.where(parsed.notna(), None)

    for column in NUMERIC_COLUMNS:
        if column not in out.columns:
            out[column] = 0.0
        raw = out[column].astype("string").fillna("").str.strip()
        cleaned = raw.str.replace(",", "", regex=False)
        cleaned = cleaned.str.replace("₹", "", regex=False).str.replace("%", "", regex=False)
        cleaned = cleaned.str.replace(r"^\((.*)\)$", r"-\1", regex=True)
        numeric = pd.to_numeric(cleaned.replace("", "0"), errors="coerce")
        invalid = numeric.isna() | ~numeric.map(lambda value: math.isfinite(float(value)))
        if invalid.any():
            errors.append(f"{PO_LABELS[column]} contains non-numeric or non-finite values.")
        elif column != "gst_rate" and (numeric < 0).any():
            errors.append(f"{PO_LABELS[column]} cannot contain negative values.")
        out[column] = numeric

    if "month" not in out.columns:
        out["month"] = ""
    blank_month = out["month"].isna() | out["month"].astype("string").str.strip().eq("")
    if "po_date" in out.columns:
        out.loc[blank_month, "month"] = pd.to_datetime(
            out.loc[blank_month, "po_date"], errors="coerce", format="mixed"
        ).dt.strftime("%b %Y")

    if "print_for_payment" in out.columns:
        normalized_print = out["print_for_payment"].astype("string").fillna("").str.strip().str.upper()
        normalized_print = normalized_print.replace({"YES": "Y", "NO": "N", "TRUE": "Y", "FALSE": "N"})
        invalid_print = ~normalized_print.isin(["", "Y", "N"])
        if invalid_print.any():
            errors.append("Print for payment (Y/N) must contain Y or N.")
        out["print_for_payment"] = normalized_print

    return out, errors


def create_purchase_orders(session, frame: pd.DataFrame) -> int:
    """Append validated PO rows. Repeated PO numbers are allowed for multi-line orders."""
    if frame.empty:
        raise ValueError("There are no purchase order records to import.")

    records = []
    for row in frame.to_dict(orient="records"):
        values = {}
        for column in PO_COLUMNS:
            value = row.get(column)
            if pd.isna(value):
                value = None
            values[column] = value

        records.append(PurchaseOrder(
            month=str(values["month"] or ""),
            po_type=str(values["po_type"] or ""),
            channel=str(values["channel"] or ""),
            region_national=str(values["region_national"] or ""),
            rtmm=str(values["rtmm"] or ""),
            brand=str(values["brand"] or ""),
            elements=str(values["elements"] or ""),
            activity_name=str(values["activity_name"] or ""),
            vendor_name=str(values["vendor_name"] or ""),
            qty=float(values["qty"] or 0),
            total_amount_wo_gst=float(values["total_amount_wo_gst"] or 0),
            gst_amount=float(values["gst_amount"] or 0),
            gst_rate=float(values["gst_rate"] or 0),
            total_amount_with_gst=float(values["total_amount_with_gst"] or 0),
            invoice_no=str(values["invoice_no"] or ""),
            invoice_date=values["invoice_date"],
            invoice_amount=float(values["invoice_amount"] or 0),
            po_number=str(values["po_number"]).strip(),
            po_date=values["po_date"],
            po_validity=str(values["po_validity"] or ""),
            po_status=str(values["po_status"] or ""),
            print_for_payment=str(values["print_for_payment"] or ""),
            remarks=str(values["remarks"] or ""),
            due_date=values["due_date"],
            payment_status=str(values["payment_status"] or ""),
        ))

    session.add_all(records)
    session.flush()
    return len(records)



def purchase_orders_to_frame(records) -> pd.DataFrame:
    """Convert database purchase order records to the standard internal columns."""
    rows = []
    for record in records:
        rows.append({column: getattr(record, column) for column in PO_COLUMNS})
    return pd.DataFrame(rows, columns=PO_COLUMNS)

def purchase_order_template() -> pd.DataFrame:
    """Return an empty import template with the user's requested headings."""
    return pd.DataFrame(columns=[PO_LABELS[column] for column in PO_COLUMNS])
