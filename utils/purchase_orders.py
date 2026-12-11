"""Purchase order workbook ingestion, normalization, validation and lookup data."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import math
import re

import pandas as pd

from database.db import PurchaseOrder, PurchaseOrderDispatch


PO_COLUMNS = [
    "month", "po_type", "channel", "region_national", "rtmm", "brand", "elements",
    "activity_name", "vendor_name", "qty", "total_amount_wo_gst", "gst_amount",
    "gst_rate", "total_amount_with_gst", "invoice_no", "invoice_date",
    "invoice_amount", "po_number", "po_date", "po_validity", "po_status",
    "print_for_payment", "remarks", "due_date", "due_status", "due_days",
    "payment_status", "payment_status_detail", "source_sheet",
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
    "due_status": "Due Status",
    "due_days": "Due in Days",
    "payment_status": "Payment Status",
    "payment_status_detail": "Payment Status Detail",
    "source_sheet": "Source Sheet",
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
    "due_status": {"due_status", "due_status_flag"},
    "due_days": {"due_days", "days_to_due", "remaining_days"},
    "payment_status": {"payment_status", "payment_state"},
    "payment_status_detail": {"payment_status_detail", "payment_status_remarks"},
    "source_sheet": {"source_sheet"},
}

DISPATCH_COLUMNS = [
    "month", "asset_code", "po_number", "po_date", "po_value", "vendor_code",
    "vendor_name", "invoice_no", "invoice_date", "invoice_amount",
    "asset_car_form_status", "logistics_vendor_code", "logistics_vendor",
    "logistics_po_number", "logistics_po_date", "logistics_po_value",
    "logistics_invoice_no", "logistics_invoice_date", "logistics_invoice_amount",
    "qty", "logistics_car_form_status", "asset_name", "store_name", "state",
    "store_address",
]

DISPATCH_LABELS = {
    "month": "Month",
    "asset_code": "Asset Code",
    "po_number": "PO Number",
    "po_date": "Asset PO Date",
    "po_value": "Asset PO Value",
    "vendor_code": "Vendor Code",
    "vendor_name": "Vendor Name",
    "invoice_no": "Asset Invoice No.",
    "invoice_date": "Asset Invoice Date",
    "invoice_amount": "Asset Invoice Amount",
    "asset_car_form_status": "Asset Car Form Status",
    "logistics_vendor_code": "Logistics Vendor Code",
    "logistics_vendor": "Logistics Vendor",
    "logistics_po_number": "Logistics Vendor PO Number",
    "logistics_po_date": "Logistics PO Date",
    "logistics_po_value": "Logistics PO Value",
    "logistics_invoice_no": "Logistics Invoice No.",
    "logistics_invoice_date": "Logistics Invoice Date",
    "logistics_invoice_amount": "Logistics Invoice Amount",
    "qty": "QTY",
    "logistics_car_form_status": "Logistics Car Form Status",
    "asset_name": "Asset Name",
    "store_name": "Store Name",
    "state": "State",
    "store_address": "Store Address",
}

DISPATCH_ALIASES = {
    "month": {"month"},
    "asset_code": {"asset_code"},
    "po_number": {"po_no", "po_number"},
    "po_date": {"po_date"},
    "po_value": {"po_value"},
    "vendor_code": {"vendor_code"},
    "vendor_name": {"vendor_name"},
    "invoice_no": {"invoice_no"},
    "invoice_date": {"invoice_date"},
    "invoice_amount": {"invoice_amount"},
    "car_form": {"car_form"},
    "logistics_vendor_code": {"logisitic_vendor_code", "logistic_vendor_code", "logistics_vendor_code"},
    "logistics_vendor": {"logisitic_vendor", "logistic_vendor", "logistics_vendor"},
    "logistics_po_number": {
        "logisitc_vendor_po_no", "logistic_vendor_po_no",
        "logistic_po_no", "logistics_po_number",
    },
    "qty": {"qty", "quantity"},
    "asset_name": {"asset_name"},
    "store_name": {"store_name"},
    "state": {"state"},
    "store_address": {"store_address", "address"},
}

DATE_COLUMNS = ("po_date", "invoice_date", "due_date")
NUMERIC_COLUMNS = (
    "qty", "total_amount_wo_gst", "gst_amount", "gst_rate",
    "total_amount_with_gst", "invoice_amount", "due_days",
)
REQUIRED = ("po_number", "vendor_name")
ERROR_TOKENS = {"#REF!", "#N/A", "#NAME?", "#VALUE!", "#DIV/0!", "#NUM!", "#NULL!"}


def _normalize_header(value: object) -> str:
    header = str(value or "").replace("\ufeff", "").strip().casefold()
    header = re.sub(r"[^a-z0-9]+", "_", header).strip("_")
    # Excel readers suffix repeated headers with .1/.2; normalize those for position mapping.
    header = re.sub(r"_\d+$", "", header)
    return re.sub(r"_+", "_", header)


def _clean_error(value):
    if isinstance(value, str) and value.strip().upper() in ERROR_TOKENS:
        return None
    return value


def _clean_po_number(value) -> str:
    value = _clean_error(value)
    if value is None or pd.isna(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    result = str(value).strip()
    if result.upper() in {"NA", "N/A", "NONE", "NULL"}:
        return ""
    if result.endswith(".0") and result[:-2].isdigit():
        result = result[:-2]
    return result


def _parse_date(value):
    value = _clean_error(value)
    if value is None or pd.isna(value) or str(value).strip() == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and 1 <= float(value) <= 100000:
        # Excel 1900 date system.
        return (datetime(1899, 12, 30) + timedelta(days=float(value))).date()
    parsed = pd.to_datetime(value, errors="coerce", dayfirst=True, format="mixed")
    return None if pd.isna(parsed) else parsed.date()


def _parse_numeric(value, percent=False, allow_negative=False):
    value = _clean_error(value)
    if value is None or pd.isna(value) or str(value).strip() == "":
        return 0.0
    had_percent = isinstance(value, str) and "%" in value
    text = str(value).strip().replace(",", "").replace("₹", "").replace("%", "")
    text = re.sub(r"^\((.*)\)$", r"-\1", text)
    number = float(text)
    if percent and (had_percent or number > 1):
        number /= 100
    if not math.isfinite(number):
        raise ValueError("Non-finite numeric value.")
    if not allow_negative and number < 0:
        raise ValueError("Negative values are not allowed.")
    return number


def _month_text(value, po_date_value=None) -> str:
    value = _clean_error(value)
    if value is not None and not pd.isna(value) and str(value).strip():
        if isinstance(value, (datetime, date)):
            return value.strftime("%b %Y")
        if isinstance(value, (int, float)) and 20000 <= float(value) <= 80000:
            return (datetime(1899, 12, 30) + timedelta(days=float(value))).strftime("%b %Y")
        parsed = pd.to_datetime(value, errors="coerce", dayfirst=True, format="mixed")
        if not pd.isna(parsed):
            return parsed.strftime("%b %Y")
        return str(value).strip()
    if po_date_value:
        return po_date_value.strftime("%b %Y")
    return ""


def read_purchase_order_workbook(file) -> dict:
    """Read the supplied workbook's PO, CPM and asset-dispatch sheets.

    A single-sheet CSV/XLSX template is also supported as a flat PO register.
    """
    name = str(getattr(file, "name", "")).lower()
    if hasattr(file, "seek"):
        file.seek(0)

    if name.endswith(".csv"):
        return {
            "po_sheets": [("Uploaded CSV", pd.read_csv(file, dtype=object, keep_default_na=False))],
            "dispatch_sheet": None,
            "ignored_sheets": [],
        }

    if not name.endswith(".xlsx"):
        raise ValueError("Upload a CSV or XLSX purchase order workbook.")

    book = pd.ExcelFile(file, engine="openpyxl")
    normalized_names = {_normalize_header(sheet): sheet for sheet in book.sheet_names}
    po_sheets = []
    dispatch_sheet = None
    ignored = []

    for canonical_name in ("purchase_order", "cpm"):
        actual_name = normalized_names.get(canonical_name)
        if actual_name:
            po_sheets.append((
                actual_name,
                pd.read_excel(book, sheet_name=actual_name, dtype=object),
            ))

    dispatch_name = normalized_names.get("assets_po_dispatch_details")
    if dispatch_name:
        dispatch_sheet = (
            dispatch_name,
            pd.read_excel(book, sheet_name=dispatch_name, dtype=object),
        )

    recognized = {name for name, _frame in po_sheets}
    if dispatch_sheet:
        recognized.add(dispatch_sheet[0])

    if not po_sheets and not dispatch_sheet:
        if len(book.sheet_names) == 1:
            actual_name = book.sheet_names[0]
            po_sheets = [(
                actual_name,
                pd.read_excel(book, sheet_name=actual_name, dtype=object),
            )]
        else:
            raise ValueError(
                "Workbook sheet names were not recognized. Expected Purchase Order, "
                "CPM and/or Assets PO dispatch Details."
            )

    ignored = [sheet for sheet in book.sheet_names if sheet not in recognized]
    return {
        "po_sheets": po_sheets,
        "dispatch_sheet": dispatch_sheet,
        "ignored_sheets": ignored,
    }


def _mapped_columns(frame: pd.DataFrame, aliases: dict, duplicate_targets: dict | None = None):
    lookup = {}
    for canonical, values in aliases.items():
        for value in set(values) | {canonical}:
            lookup[_normalize_header(value)] = canonical

    recognized = []
    totals = {}
    for position, header in enumerate(frame.columns):
        canonical = lookup.get(_normalize_header(header))
        if canonical:
            totals[canonical] = totals.get(canonical, 0) + 1
            recognized.append((position, canonical))

    seen = {}
    mapping = {}
    for position, canonical in recognized:
        seen[canonical] = seen.get(canonical, 0) + 1
        occurrence = seen[canonical]
        if (
            duplicate_targets
            and canonical in duplicate_targets
            and totals.get(canonical, 0) > 1
        ):
            targets = duplicate_targets[canonical]
            target = targets[occurrence - 1] if occurrence <= len(targets) else f"{canonical}_extra_{occurrence}"
        else:
            target = canonical
        mapping[position] = target
    return mapping


def _merge_duplicate_series(series_list, label):
    if len(series_list) == 1:
        return series_list[0]
    merged = series_list[0].copy()
    for additional in series_list[1:]:
        left = merged.map(_clean_error).astype("string").fillna("").str.strip()
        right = additional.map(_clean_error).astype("string").fillna("").str.strip()
        conflict = left.ne("") & right.ne("") & left.ne(right)
        if conflict.any():
            raise ValueError(
                f"The workbook has conflicting duplicate '{label}' columns. "
                "The columns were kept separate only for known Due Date/Payment Status fields."
            )
        merged = merged.where(left.ne(""), additional)
    return merged


def normalize_purchase_order_columns(frame: pd.DataFrame, source_sheet="Manual Upload") -> pd.DataFrame:
    """Normalize PO sheet headings, including the repeated Due Date/Payment Status columns."""
    mapping = _mapped_columns(
        frame,
        ALIASES,
        duplicate_targets={
            "due_date": ("due_status", "due_days", "due_date_extra"),
            "payment_status": ("payment_status", "payment_status_detail"),
        },
    )
    grouped = {}
    for position, target in mapping.items():
        grouped.setdefault(target, []).append(frame.iloc[:, position].map(_clean_error))

    normalized = pd.DataFrame(index=frame.index)
    for column, series_list in grouped.items():
        normalized[column] = _merge_duplicate_series(series_list, PO_LABELS.get(column, column))

    if "po_number" in normalized.columns:
        normalized["po_number"] = normalized["po_number"].map(_clean_po_number)

    # CPM has paired invoice rows where the second row repeats the PO Number
    # but leaves the PO-level details blank. Carry forward only within that same PO.
    carry_forward_columns = (
        "month", "po_type", "channel", "region_national", "rtmm", "brand",
        "elements", "activity_name", "vendor_name", "qty", "total_amount_wo_gst",
        "gst_amount", "gst_rate", "total_amount_with_gst", "po_date", "po_validity",
        "po_status", "print_for_payment", "remarks", "due_date", "due_status",
        "due_days", "payment_status", "payment_status_detail",
    )
    if "po_number" in normalized.columns:
        last_values = {}
        for row_index, row in normalized.iterrows():
            key = _clean_po_number(row.get("po_number"))
            if not key:
                continue
            for column in carry_forward_columns:
                if column not in normalized.columns:
                    continue
                value = normalized.at[row_index, column]
                blank = value is None or pd.isna(value) or str(value).strip() == ""
                if blank and (key, column) in last_values:
                    normalized.at[row_index, column] = last_values[(key, column)]
                elif not blank:
                    last_values[(key, column)] = value

    if "source_sheet" not in normalized.columns:
        normalized["source_sheet"] = source_sheet

    return normalized


def validate_purchase_order_frame(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Normalize dates/amounts and validate the PO identity fields."""
    if frame.empty:
        return frame.copy(), ["The uploaded PO sheet contains no rows."]

    out = frame.copy()
    errors = []
    missing = [PO_LABELS[column] for column in REQUIRED if column not in out.columns]
    if missing:
        return out, [f"Missing required columns: {', '.join(missing)}."]

    for column in PO_COLUMNS:
        if column in out.columns:
            out[column] = out[column].map(_clean_error)

    out["po_number"] = out["po_number"].map(_clean_po_number)
    for column in ("po_date", "invoice_date", "due_date"):
        if column not in out.columns:
            out[column] = None
        raw_values = out[column].copy()
        parsed = raw_values.map(_parse_date)
        invalid = [
            not (value is None or pd.isna(value) or str(value).strip() == "")
            and parsed_value is None
            for value, parsed_value in zip(raw_values, parsed)
        ]
        if any(invalid):
            errors.append(f"{PO_LABELS[column]} contains invalid dates.")
        out[column] = parsed

    if out["po_number"].astype(str).str.strip().eq("").any():
        errors.append("PO Number contains blank values.")
    if out["vendor_name"].isna().any() or out["vendor_name"].astype(str).str.strip().eq("").any():
        errors.append("Vendor Name contains blank values.")

    for column in NUMERIC_COLUMNS:
        if column not in out.columns:
            out[column] = None if column == "due_days" else 0.0
        parsed_values = []
        for value in out[column]:
            try:
                if column == "due_days" and isinstance(value, (datetime, date, pd.Timestamp)):
                    parsed = (pd.Timestamp(value).date() - date(1899, 12, 30)).days
                    parsed_values.append(float(parsed))
                else:
                    parsed_values.append(_parse_numeric(
                        value, percent=(column == "gst_rate"), allow_negative=(column == "due_days")
                    ))
            except (TypeError, ValueError):
                errors.append(f"{PO_LABELS[column]} contains invalid numeric values.")
                parsed_values.append(0.0)
        out[column] = parsed_values

    for column in ("month", "po_type", "channel", "region_national", "rtmm", "brand",
                   "elements", "activity_name", "vendor_name", "invoice_no", "po_validity",
                   "po_status", "print_for_payment", "remarks", "due_status",
                   "payment_status", "payment_status_detail", "source_sheet"):
        if column not in out.columns:
            out[column] = ""
        out[column] = out[column].map(
            lambda value: "" if value is None or pd.isna(value) else str(value).strip()
        )

    out["month"] = [
        _month_text(month, po_date)
        for month, po_date in zip(out["month"], out["po_date"])
    ]
    if "print_for_payment" in out:
        normalized_print = out["print_for_payment"].astype(str).str.strip().str.upper()
        normalized_print = normalized_print.replace({
            "YES": "Y", "NO": "N", "TRUE": "Y", "FALSE": "N",
        })
        invalid = ~normalized_print.isin(["", "Y", "N"])
        if invalid.any():
            errors.append("Print for payment (Y/N) must contain Y or N.")
        out["print_for_payment"] = normalized_print

    return out, sorted(set(errors))


def normalize_dispatch_columns(frame: pd.DataFrame) -> pd.DataFrame:
    """Map the duplicate columns in Assets PO dispatch Details by their left-to-right role."""
    mapping = _mapped_columns(
        frame,
        DISPATCH_ALIASES,
        duplicate_targets={
            "po_date": ("po_date", "logistics_po_date"),
            "po_value": ("po_value", "logistics_po_value"),
            "invoice_no": ("invoice_no", "logistics_invoice_no"),
            "invoice_date": ("invoice_date", "logistics_invoice_date"),
            "invoice_amount": ("invoice_amount", "logistics_invoice_amount"),
            "car_form": ("asset_car_form_status", "logistics_car_form_status"),
        },
    )
    grouped = {}
    for position, target in mapping.items():
        grouped.setdefault(target, []).append(frame.iloc[:, position].map(_clean_error))

    normalized = pd.DataFrame(index=frame.index)
    for column, series_list in grouped.items():
        normalized[column] = _merge_duplicate_series(series_list, column)

    if "po_number" in normalized:
        normalized["po_number"] = normalized["po_number"].map(_clean_po_number)
    if "logistics_po_number" in normalized:
        normalized["logistics_po_number"] = normalized["logistics_po_number"].map(_clean_po_number)

    return normalized


DISPATCH_DATE_COLUMNS = (
    "po_date", "invoice_date", "logistics_po_date", "logistics_invoice_date",
)
DISPATCH_NUMERIC_COLUMNS = (
    "po_value", "invoice_amount", "logistics_po_value",
    "logistics_invoice_amount", "qty",
)


def validate_dispatch_frame(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    if frame.empty:
        return frame.copy(), ["The asset dispatch sheet contains no rows."]
    out = frame.copy()
    errors = []
    if "po_number" not in out.columns:
        return out, ["Missing required column: PO No."]

    for column in DISPATCH_DATE_COLUMNS:
        if column not in out.columns:
            out[column] = None
        parsed = out[column].map(_parse_date)
        out[column] = parsed

    out["po_number"] = out["po_number"].map(_clean_po_number)
    if "logistics_po_number" not in out:
        out["logistics_po_number"] = ""

    for column in ("po_number", "logistics_po_number"):
        out[column] = out[column].map(_clean_po_number)
    if out["po_number"].eq("").any():
        errors.append("PO No contains blank values.")

    for column in DISPATCH_NUMERIC_COLUMNS:
        if column not in out:
            out[column] = 0.0
        parsed = []
        for value in out[column]:
            try:
                parsed.append(_parse_numeric(value))
            except (TypeError, ValueError):
                errors.append(f"{column} contains invalid numeric values.")
                parsed.append(0.0)
        out[column] = parsed

    string_columns = [
        "month", "asset_code", "vendor_code", "vendor_name", "invoice_no",
        "asset_car_form_status", "logistics_vendor_code", "logistics_vendor",
        "logistics_invoice_no", "logistics_car_form_status", "asset_name",
        "store_name", "state", "store_address",
    ]
    for column in string_columns:
        if column not in out:
            out[column] = ""
        out[column] = out[column].map(
            lambda value: "" if value is None or pd.isna(value) else str(value).strip()
        )
    out["month"] = [
        _month_text(month, po_date)
        for month, po_date in zip(out["month"], out["po_date"])
    ]
    return out, sorted(set(errors))


def create_purchase_orders(session, frame: pd.DataFrame) -> int:
    """Append purchase order rows. Repeated PO numbers are valid invoice/line rows."""
    if frame.empty:
        raise ValueError("There are no purchase order records to import.")

    records = []
    for row in frame.to_dict(orient="records"):
        records.append(PurchaseOrder(
            month=str(row.get("month") or ""),
            po_type=str(row.get("po_type") or ""),
            channel=str(row.get("channel") or ""),
            region_national=str(row.get("region_national") or ""),
            rtmm=str(row.get("rtmm") or ""),
            brand=str(row.get("brand") or ""),
            elements=str(row.get("elements") or ""),
            activity_name=str(row.get("activity_name") or ""),
            vendor_name=str(row.get("vendor_name") or ""),
            qty=float(row.get("qty") or 0),
            total_amount_wo_gst=float(row.get("total_amount_wo_gst") or 0),
            gst_amount=float(row.get("gst_amount") or 0),
            gst_rate=float(row.get("gst_rate") or 0),
            total_amount_with_gst=float(row.get("total_amount_with_gst") or 0),
            invoice_no=str(row.get("invoice_no") or ""),
            invoice_date=row.get("invoice_date"),
            invoice_amount=float(row.get("invoice_amount") or 0),
            po_number=_clean_po_number(row.get("po_number")),
            po_date=row.get("po_date"),
            po_validity=str(row.get("po_validity") or ""),
            po_status=str(row.get("po_status") or ""),
            print_for_payment=str(row.get("print_for_payment") or ""),
            remarks=str(row.get("remarks") or ""),
            due_date=row.get("due_date"),
            due_status=str(row.get("due_status") or ""),
            due_days=float(row["due_days"]) if row.get("due_days") is not None else None,
            payment_status=str(row.get("payment_status") or ""),
            payment_status_detail=str(row.get("payment_status_detail") or ""),
            source_sheet=str(row.get("source_sheet") or "Manual Upload"),
        ))
    session.add_all(records)
    session.flush()
    return len(records)


def create_purchase_order_dispatch_records(session, frame: pd.DataFrame) -> int:
    """Append asset-dispatch rows, indexed by both source and logistics PO number."""
    if frame.empty:
        return 0
    records = []
    for row in frame.to_dict(orient="records"):
        records.append(PurchaseOrderDispatch(
            month=str(row.get("month") or ""),
            asset_code=str(row.get("asset_code") or ""),
            po_number=_clean_po_number(row.get("po_number")),
            po_date=row.get("po_date"),
            po_value=float(row.get("po_value") or 0),
            vendor_code=str(row.get("vendor_code") or ""),
            vendor_name=str(row.get("vendor_name") or ""),
            invoice_no=str(row.get("invoice_no") or ""),
            invoice_date=row.get("invoice_date"),
            invoice_amount=float(row.get("invoice_amount") or 0),
            asset_car_form_status=str(row.get("asset_car_form_status") or ""),
            logistics_vendor_code=str(row.get("logistics_vendor_code") or ""),
            logistics_vendor=str(row.get("logistics_vendor") or ""),
            logistics_po_number=_clean_po_number(row.get("logistics_po_number")),
            logistics_po_date=row.get("logistics_po_date"),
            logistics_po_value=float(row.get("logistics_po_value") or 0),
            logistics_invoice_no=str(row.get("logistics_invoice_no") or ""),
            logistics_invoice_date=row.get("logistics_invoice_date"),
            logistics_invoice_amount=float(row.get("logistics_invoice_amount") or 0),
            qty=float(row.get("qty") or 0),
            logistics_car_form_status=str(row.get("logistics_car_form_status") or ""),
            asset_name=str(row.get("asset_name") or ""),
            store_name=str(row.get("store_name") or ""),
            state=str(row.get("state") or ""),
            store_address=str(row.get("store_address") or ""),
        ))
    session.add_all(records)
    session.flush()
    return len(records)


def purchase_orders_to_frame(records) -> pd.DataFrame:
    """Convert purchase order ORM records into the standard report frame."""
    rows = [{column: getattr(record, column) for column in PO_COLUMNS} for record in records]
    return pd.DataFrame(rows, columns=PO_COLUMNS)


def purchase_order_dispatch_to_frame(records) -> pd.DataFrame:
    """Convert asset-dispatch ORM records into the standard report frame."""
    rows = [{column: getattr(record, column) for column in DISPATCH_COLUMNS} for record in records]
    return pd.DataFrame(rows, columns=DISPATCH_COLUMNS)


def purchase_order_template() -> pd.DataFrame:
    """Return the standard single-sheet PO template."""
    return pd.DataFrame(columns=[PO_LABELS[column] for column in PO_COLUMNS if column != "source_sheet"])
