"""CSV/XLSX normalization, validation, and database import helpers."""
import math
import re

import pandas as pd
from sqlalchemy.exc import IntegrityError

from database.db import Sales, Lead, Campaign, Target

ALIASES = {
    "date": ["date", "sale_date", "closed_date", "campaign_date"],
    "created_at": ["created_at", "lead_date", "created_date"],
    "period_start": ["period_start", "start_date"],
    "period_end": ["period_end", "end_date"],
    "deal_id": ["deal_id", "sale_id", "opportunity_id"],
    "lead_id": ["lead_id"],
    "owner": ["owner", "salesperson", "employee", "assigned_to", "username"],
    "division": ["division", "business_division"],
    "zone": ["zone", "sales_zone"],
    "state": ["state", "province"],
    "city": ["city", "town"],
    "employee_designation": ["employee_designation", "designation", "job_title"],
    "employee_name": ["employee_name", "salesperson_name", "staff_name"],
    "employee_code": ["employee_code", "emp_code", "staff_code"],
    "client_type": ["client_type", "customer_type", "account_type"],
    "sub_type": ["sub_type", "client_sub_type", "customer_sub_type"],
    "region": ["region", "territory", "location"],
    "product": ["product", "service", "sku"],
    "channel": ["channel", "source_channel", "marketing_channel"],
    "customer": ["customer", "account", "client"],
    "status": ["status", "stage", "deal_status"],
    "revenue": ["revenue", "amount", "deal_value", "sales_amount"],
    "source": ["source", "lead_source"],
    "campaign": ["campaign", "campaign_name"],
    "spend": ["spend", "cost", "marketing_spend"],
    "impressions": ["impressions", "views"],
    "clicks": ["clicks"],
    "leads": ["leads", "leads_generated"],
    "conversions": ["conversions", "purchases"],
    "attributed_revenue": ["attributed_revenue", "conversion_revenue"],
    "metric": ["metric", "target_metric"],
    "target": ["target", "target_value"],
}
REQUIRED = {
    "Sales": ["date", "deal_id", "owner", "status", "revenue"],
    "Leads": ["created_at", "lead_id", "status"],
    "Campaigns": ["date", "campaign", "channel", "spend", "impressions", "clicks", "leads", "conversions", "attributed_revenue"],
    "Targets": ["owner", "metric", "target", "period_start", "period_end"],
}
DATE_COLUMNS = {
    "Sales": ["date"], "Leads": ["created_at"], "Campaigns": ["date"],
    "Targets": ["period_start", "period_end"],
}
NUMERIC_COLUMNS = {
    "Sales": ["revenue"], "Leads": [],
    "Campaigns": ["spend", "impressions", "clicks", "leads", "conversions", "attributed_revenue"],
    "Targets": ["target"],
}
INTEGER_COLUMNS = {"Sales": [], "Leads": [], "Campaigns": ["impressions", "clicks", "leads", "conversions"], "Targets": []}
STRING_COLUMNS = {
    "Sales": [
        "deal_id", "owner", "region", "product", "channel", "customer", "status",
        "division", "zone", "state", "city", "employee_designation",
        "employee_name", "employee_code", "client_type", "sub_type",
    ],
    "Leads": ["lead_id", "owner", "source", "region", "status"],
    "Campaigns": ["campaign", "channel"],
    "Targets": ["owner", "metric"],
}


def read_upload(file):
    """Read a supported CSV or XLSX upload into a DataFrame."""
    name = str(getattr(file, "name", "")).lower()
    if hasattr(file, "seek"):
        file.seek(0)
    if name.endswith(".csv"):
        # Preserve business IDs such as 000123 instead of letting pandas parse them as integers.
        return pd.read_csv(file, dtype=str, keep_default_na=True)
    if name.endswith(".xlsx"):
        return pd.read_excel(file, engine="openpyxl")
    raise ValueError("Unsupported file type. Upload a CSV or XLSX file.")


def normalize_columns(df, dataset):
    """Normalize headers and map common aliases to the selected dataset schema."""
    if dataset not in REQUIRED:
        raise ValueError("Select a valid dataset before normalizing the upload.")
    out = df.copy()
    out.columns = [
        re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", str(column).strip().lower().replace("\ufeff", ""))).strip("_")
        for column in out.columns
    ]

    rename = {}
    id_target = {"Sales": "deal_id", "Leads": "lead_id"}.get(dataset)
    if "id" in out.columns and id_target:
        rename["id"] = id_target

    for canonical, aliases in ALIASES.items():
        matches = [alias for alias in aliases if alias in out.columns and alias not in rename]
        if canonical in out.columns:
            for alias in matches:
                rename[alias] = canonical
        elif matches:
            for alias in matches:
                rename[alias] = canonical

    out = out.rename(columns=rename)

    # CRM exports commonly identify the salesperson by Employee Name rather than Owner.
    # Keep the database's required owner field populated without discarding either column.
    if dataset == "Sales":
        if "owner" not in out.columns and "employee_name" in out.columns:
            out["owner"] = out["employee_name"]
        if "employee_name" not in out.columns and "owner" in out.columns:
            out["employee_name"] = out["owner"]

    duplicates = out.columns[out.columns.duplicated()].unique().tolist()
    if duplicates:
        raise ValueError(f"Multiple uploaded columns map to the same field: {', '.join(duplicates)}.")
    return out


def validate_frame(dataset, df):
    """Validate required fields, dates, numeric values and ID uniqueness."""
    if dataset not in REQUIRED:
        raise ValueError(f"Unsupported dataset: {dataset}")
    if not isinstance(df, pd.DataFrame):
        raise ValueError("The upload could not be read as a table.")
    if df.empty:
        return df.copy(), ["The uploaded file contains no data rows."]

    out = df.copy()
    errors = []
    missing = [column for column in REQUIRED[dataset] if column not in out.columns]
    if missing:
        return out, [f"Missing required columns: {', '.join(missing)}."]

    for column in STRING_COLUMNS[dataset]:
        if column in out.columns:
            out[column] = out[column].map(lambda value: value.strip() if isinstance(value, str) else value)

    for column in REQUIRED[dataset]:
        if column in out.columns:
            blank = out[column].isna()
            if pd.api.types.is_object_dtype(out[column]) or pd.api.types.is_string_dtype(out[column]):
                blank = blank | out[column].astype("string").str.strip().eq("").fillna(False)
            if blank.any():
                errors.append(f"{column} contains blank required values.")

    for column in DATE_COLUMNS[dataset]:
        out[column] = pd.to_datetime(out[column], errors="coerce").dt.date
        if out[column].isna().any():
            errors.append(f"{column} contains invalid or blank dates.")

    for column in NUMERIC_COLUMNS[dataset]:
        out[column] = pd.to_numeric(out[column], errors="coerce")
        values = out[column].dropna().tolist()
        if out[column].isna().any() or any(not math.isfinite(float(value)) for value in values):
            errors.append(f"{column} contains missing, non-numeric, or non-finite values.")
        elif (out[column] < 0).any():
            errors.append(f"{column} cannot contain negative values.")
        elif column in INTEGER_COLUMNS[dataset] and any(float(value) % 1 != 0 for value in values):
            errors.append(f"{column} must contain whole numbers.")

    if dataset in ("Sales", "Leads"):
        id_column = "deal_id" if dataset == "Sales" else "lead_id"
        valid_ids = out[id_column].dropna().astype(str).str.strip()
        if valid_ids.duplicated().any():
            errors.append(f"Duplicate {id_column} values found within the uploaded file.")

    if dataset == "Targets":
        valid_dates = out[["period_start", "period_end"]].dropna()
        if (valid_dates["period_start"] > valid_dates["period_end"]).any():
            errors.append("Target period start must be on or before end.")

    return out, errors


def import_records(session, dataset, df):
    """Insert all validated records atomically; roll back the batch on conflicts."""
    if dataset not in REQUIRED:
        raise ValueError(f"Unsupported dataset: {dataset}")
    if df.empty:
        raise ValueError("There are no records to import.")

    records = []
    for row in df.to_dict(orient="records"):
        data = {key: (None if pd.isna(value) else value) for key, value in row.items()}
        if dataset == "Sales":
            obj = Sales(
                deal_id=str(data["deal_id"]), date=data["date"], owner=str(data["owner"]),
                region=str(data.get("region") or ""), product=str(data.get("product") or ""),
                channel=str(data.get("channel") or ""), customer=str(data.get("customer") or ""),
                status=str(data["status"]), revenue=float(data["revenue"]),
                division=str(data.get("division") or ""), zone=str(data.get("zone") or ""),
                state=str(data.get("state") or ""), city=str(data.get("city") or ""),
                employee_designation=str(data.get("employee_designation") or ""),
                employee_name=str(data.get("employee_name") or data.get("owner") or ""),
                employee_code=str(data.get("employee_code") or ""),
                client_type=str(data.get("client_type") or ""), sub_type=str(data.get("sub_type") or ""),
            )
        elif dataset == "Leads":
            obj = Lead(
                lead_id=str(data["lead_id"]), created_at=data["created_at"],
                owner=str(data.get("owner") or ""), source=str(data.get("source") or ""),
                region=str(data.get("region") or ""), status=str(data["status"]),
            )
        elif dataset == "Campaigns":
            obj = Campaign(
                campaign=str(data["campaign"]), date=data["date"], channel=str(data["channel"]),
                spend=float(data["spend"]), impressions=int(data["impressions"]),
                clicks=int(data["clicks"]), leads=int(data["leads"]),
                conversions=int(data["conversions"]), attributed_revenue=float(data["attributed_revenue"]),
            )
        else:
            obj = Target(
                owner=str(data["owner"]), metric=str(data["metric"]), target=float(data["target"]),
                period_start=data["period_start"], period_end=data["period_end"],
            )
        records.append(obj)

    try:
        session.add_all(records)
        session.flush()
    except Exception as exc:
        session.rollback()
        if isinstance(exc, IntegrityError):
            raise ValueError("An uploaded ID conflicts with an existing record. The entire upload was rolled back.") from exc
        raise
    return len(records)
