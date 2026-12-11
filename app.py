"""RevenueOS sales CRM dashboard."""
import hmac
from datetime import date
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st
from sqlalchemy import select

from database.db import (
    Activity, PurchaseOrder, PurchaseOrderDispatch, Sales, Target, get_session, init_db,
)
from utils.auth import verify_password
from utils.crm import add_opportunity_outcome, normalize_target_metric
from utils.data import import_records, normalize_columns, read_upload, validate_frame
from utils.metrics import money, safe_div
from utils.reporting import apply_column_filter, build_excel_workbook
from utils.purchase_orders import (
    PO_COLUMNS,
    PO_LABELS,
    DISPATCH_COLUMNS,
    DISPATCH_LABELS,
    create_purchase_order_dispatch_records,
    create_purchase_orders,
    normalize_dispatch_columns,
    normalize_purchase_order_columns,
    purchase_order_dispatch_to_frame,
    purchase_order_template,
    purchase_orders_to_frame,
    read_purchase_order_workbook,
    validate_dispatch_frame,
    validate_purchase_order_frame,
)

st.set_page_config(
    page_title="RevenueOS | Sales CRM",
    page_icon="📊",
    layout="wide",
)

ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def load_custom_styles():
    """Load the shared RevenueOS CSS theme."""
    css = (ASSETS_DIR / "style.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def render_html_fragment(filename, container=None, **values):
    """Render an HTML template, escaping all dynamic values."""
    fragment = (ASSETS_DIR / filename).read_text(encoding="utf-8")
    for key, value in values.items():
        fragment = fragment.replace("{{" + key.upper() + "}}", escape(str(value)))
    target = container if container is not None else st
    target.markdown(fragment, unsafe_allow_html=True)


load_custom_styles()
px.defaults.template = "plotly_white"
px.defaults.color_discrete_sequence = [
    "#5367E8", "#16A88A", "#F0A34A", "#8995B5", "#AB72D5", "#35A9C8"
]


def require_login():
    """Require the Admin account configured in private Streamlit Secrets."""
    try:
        auth = st.secrets["auth"]
    except Exception:
        auth = None

    required_keys = ("username", "password_salt", "password_hash")
    if not auth or any(not auth.get(key) for key in required_keys):
        st.error("Login is not configured. Add the [auth] values to private Streamlit Secrets.")
        st.code(
            '[auth]\nusername = "be2rosh"\npassword_salt = "<base64 salt>"\n'
            'password_hash = "<base64 PBKDF2 hash>"\niterations = 600000',
            language="toml",
        )
        st.stop()

    if st.session_state.get("authenticated"):
        return st.session_state.get(
            "user", {"username": str(auth["username"]), "name": "Admin"}
        )

    render_html_fragment("login_header.html")
    st.subheader("Welcome back")
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button(
            "Sign in", type="primary", use_container_width=True
        )

    if submitted:
        try:
            username_valid = hmac.compare_digest(username, str(auth["username"]))
        except (TypeError, ValueError):
            username_valid = False

        password_valid = verify_password(
            password,
            str(auth["password_salt"]),
            str(auth["password_hash"]),
            auth.get("iterations", 600000),
        )
        if username_valid and password_valid:
            st.session_state["authenticated"] = True
            st.session_state["user"] = {
                "username": str(auth["username"]),
                "name": "Admin",
            }
            st.rerun()
        st.error("Invalid username or password.")

    st.stop()


user = require_login()
init_db()

PAGES = [
    "Sales Overview",
    "Opportunity Pipeline",
    "Customer Accounts",
    "Sales Performance",
    "Sales Activities",
    "Sales Targets",
    "Purchase Orders",
    "Reports",
    "Data Management",
]


def open_import_page():
    st.session_state["workspace_page"] = "Data Management"


# Each dropdown is connected to a real CRM field already held in the sales database.
FILTERS_BY_PAGE = {
    "Sales Overview": [
        ("division", "Division", (("sales", "division"),)),
        ("zone", "Zone", (("sales", "zone"),)),
        ("state", "State", (("sales", "state"),)),
        ("city", "City", (("sales", "city"),)),
        ("employee_designation", "Employee Designation", (("sales", "employee_designation"),)),
        ("employee_name", "Employee Name", (("sales", "employee_name"), ("activities", "employee_name"), ("targets", "employee_name"))),
        ("employee_code", "Employee Code", (("sales", "employee_code"),)),
        ("client_type", "Client Type", (("sales", "client_type"),)),
        ("sub_type", "Sub Type", (("sales", "sub_type"),)),
        ("status", "Opportunity Status", (("sales", "status"),)),
        ("product", "Product", (("sales", "product"),)),
        ("customer", "Customer", (("sales", "customer"),)),
        ("sales_channel", "Sales Channel", (("sales", "channel"),)),
    ],
    "Opportunity Pipeline": [
        ("division", "Division", (("sales", "division"),)),
        ("zone", "Zone", (("sales", "zone"),)),
        ("state", "State", (("sales", "state"),)),
        ("city", "City", (("sales", "city"),)),
        ("employee_designation", "Employee Designation", (("sales", "employee_designation"),)),
        ("employee_name", "Employee Name", (("sales", "employee_name"),)),
        ("employee_code", "Employee Code", (("sales", "employee_code"),)),
        ("client_type", "Client Type", (("sales", "client_type"),)),
        ("sub_type", "Sub Type", (("sales", "sub_type"),)),
        ("status", "Opportunity Status", (("sales", "status"),)),
        ("product", "Product", (("sales", "product"),)),
        ("customer", "Customer", (("sales", "customer"),)),
        ("sales_channel", "Sales Channel", (("sales", "channel"),)),
    ],
    "Customer Accounts": [
        ("division", "Division", (("sales", "division"),)),
        ("zone", "Zone", (("sales", "zone"),)),
        ("state", "State", (("sales", "state"),)),
        ("city", "City", (("sales", "city"),)),
        ("employee_designation", "Employee Designation", (("sales", "employee_designation"),)),
        ("employee_name", "Employee Name", (("sales", "employee_name"),)),
        ("employee_code", "Employee Code", (("sales", "employee_code"),)),
        ("client_type", "Client Type", (("sales", "client_type"),)),
        ("sub_type", "Sub Type", (("sales", "sub_type"),)),
        ("customer", "Customer", (("sales", "customer"),)),
        ("product", "Product", (("sales", "product"),)),
        ("sales_channel", "Sales Channel", (("sales", "channel"),)),
    ],
    "Sales Performance": [
        ("division", "Division", (("sales", "division"),)),
        ("zone", "Zone", (("sales", "zone"),)),
        ("state", "State", (("sales", "state"),)),
        ("city", "City", (("sales", "city"),)),
        ("employee_designation", "Employee Designation", (("sales", "employee_designation"),)),
        ("employee_name", "Employee Name", (("sales", "employee_name"),)),
        ("employee_code", "Employee Code", (("sales", "employee_code"),)),
        ("client_type", "Client Type", (("sales", "client_type"),)),
        ("sub_type", "Sub Type", (("sales", "sub_type"),)),
        ("status", "Opportunity Status", (("sales", "status"),)),
        ("product", "Product", (("sales", "product"),)),
        ("sales_channel", "Sales Channel", (("sales", "channel"),)),
    ],
    "Sales Activities": [
        ("division", "Division", (("activities", "division"),)),
        ("zone", "Zone", (("activities", "zone"),)),
        ("state", "State", (("activities", "state"),)),
        ("city", "City", (("activities", "city"),)),
        ("employee_designation", "Employee Designation", (("activities", "employee_designation"),)),
        ("employee_name", "Employee Name", (("activities", "employee_name"),)),
        ("employee_code", "Employee Code", (("activities", "employee_code"),)),
        ("client_type", "Client Type", (("activities", "client_type"),)),
        ("sub_type", "Sub Type", (("activities", "sub_type"),)),
    ],
    "Sales Targets": [
        ("division", "Division", (("targets", "division"),)),
        ("zone", "Zone", (("targets", "zone"),)),
        ("state", "State", (("targets", "state"),)),
        ("city", "City", (("targets", "city"),)),
        ("employee_designation", "Employee Designation", (("targets", "employee_designation"),)),
        ("employee_name", "Employee Name", (("targets", "employee_name"),)),
        ("employee_code", "Employee Code", (("targets", "employee_code"),)),
        ("client_type", "Client Type", (("targets", "client_type"),)),
        ("sub_type", "Sub Type", (("targets", "sub_type"),)),
        ("target_metric", "Target Metric", (("targets", "metric"),)),
    ],
    "Purchase Orders": [
        ("month", "Month", (("purchase_orders", "month"), ("po_dispatch", "month"))),
        ("po_type", "PO Type", (("purchase_orders", "po_type"),)),
        ("channel", "Channel", (("purchase_orders", "channel"),)),
        ("region_national", "Region / National", (("purchase_orders", "region_national"),)),
        ("rtmm", "RTMM", (("purchase_orders", "rtmm"),)),
        ("brand", "Brand", (("purchase_orders", "brand"),)),
        ("elements", "Elements", (("purchase_orders", "elements"),)),
        ("activity_name", "Activity Name", (("purchase_orders", "activity_name"),)),
        ("vendor_name", "Vendor Name", (("purchase_orders", "vendor_name"), ("po_dispatch", "vendor_name"))),
        ("po_status", "PO Status", (("purchase_orders", "po_status"),)),
        ("due_status", "Due Status", (("purchase_orders", "due_status"),)),
        ("payment_status", "Payment Status", (("purchase_orders", "payment_status"),)),
        ("print_for_payment", "Print for payment (Y/N)", (("purchase_orders", "print_for_payment"),)),
        ("asset_car_form_status", "Asset Car Form Status", (("po_dispatch", "asset_car_form_status"),)),
        ("logistics_car_form_status", "Logistics Car Form Status", (("po_dispatch", "logistics_car_form_status"),)),
        ("source_sheet", "Source Sheet", (("purchase_orders", "source_sheet"),)),
    ],}

FILTERS_BY_REPORT_DATASET = {
    "Sales Opportunities": FILTERS_BY_PAGE["Opportunity Pipeline"],
    "Sales Activities": FILTERS_BY_PAGE["Sales Activities"],
    "Sales Targets": FILTERS_BY_PAGE["Sales Targets"],
    "Purchase Order Register": FILTERS_BY_PAGE["Purchase Orders"],
    "PO and Dispatch Report": FILTERS_BY_PAGE["Purchase Orders"],
}


def filter_options(frames, targets):
    """Build dropdown options from distinct nonblank values in CRM data."""
    values = set()
    for frame_name, column in targets:
        frame = frames.get(frame_name, pd.DataFrame())
        if column not in frame.columns or frame.empty:
            continue
        series = frame[column].dropna().astype(str).str.strip()
        values.update(
            value for value in series.tolist()
            if value and value.casefold() != "nan"
        )
    return ["All", *sorted(values, key=str.casefold)]


def filter_frames(frames, specs, selections):
    """Apply the selected dropdown values to their corresponding CRM frames."""
    filtered = {name: frame.copy() for name, frame in frames.items()}
    for key, _label, targets in specs:
        selected = selections.get(key, "All")
        if selected == "All":
            continue
        for frame_name, column in targets:
            filtered[frame_name] = apply_column_filter(
                filtered[frame_name], column, selected
            )
    return filtered


def render_filter_toolbar(context, frames, specs, current_date_range, default_start, today, include_date=True):
    """Render date and CRM dropdown filters with Apply and Reset actions."""
    state_key = f"active_report_filters_{context}"
    reset_pending_key = f"reset_report_filters_{context}"

    if st.session_state.pop(reset_pending_key, False):
        st.session_state["report_date_range"] = (default_start, today)
        st.session_state.pop(state_key, None)
        st.session_state.pop("reporting_date_range_picker", None)
        for filter_key, _label, _targets in specs:
            st.session_state.pop(f"report_filter_{context}_{filter_key}", None)
        st.rerun()

    active_filters = st.session_state.get(state_key, {}).copy()
    for filter_key, _label, targets in specs:
        if active_filters.get(filter_key, "All") not in filter_options(frames, targets):
            active_filters[filter_key] = "All"
    st.session_state[state_key] = active_filters

    selected_values = {}
    date_range_value = current_date_range

    with st.container(border=True):
        st.markdown(
            '<div class="report-filter-heading">SALES CRM FILTERS</div>',
            unsafe_allow_html=True,
        )
        st.caption(
            "Set the available PO fields, then select View Report."
            if not include_date
            else "Set the reporting period and CRM dimensions, then select View Report."
        )
        with st.form(f"report_filter_form_{context}"):
            controls = []
            if include_date:
                controls.append(("date", None, None, None))
            controls.extend(
                ("select", key, label, targets)
                for key, label, targets in specs
            )

            for row_start in range(0, len(controls), 6):
                row_columns = st.columns(6, gap="medium")
                for offset, item in enumerate(controls[row_start:row_start + 6]):
                    kind, key, label, targets = item
                    with row_columns[offset]:
                        if kind == "date":
                            date_range_value = st.date_input(
                                "Select Date Range",
                                value=current_date_range,
                                key="reporting_date_range_picker",
                            )
                        else:
                            options = filter_options(frames, targets)
                            widget_key = f"report_filter_{context}_{key}"
                            if (
                                widget_key in st.session_state
                                and st.session_state[widget_key] not in options
                            ):
                                del st.session_state[widget_key]
                            previous = active_filters.get(key, "All")
                            if previous not in options:
                                previous = "All"
                            selected_values[key] = st.selectbox(
                                label,
                                options,
                                index=options.index(previous),
                                key=widget_key,
                                disabled=len(options) == 1,
                            )

            action_columns = st.columns([1.4, 1.4, 5.2])
            with action_columns[0]:
                view_clicked = st.form_submit_button(
                    "View Report", type="primary", use_container_width=True
                )
            with action_columns[1]:
                reset_clicked = st.form_submit_button(
                    "Reset Filters", use_container_width=True
                )

    if view_clicked:
        if include_date:
            if isinstance(date_range_value, (tuple, list)) and len(date_range_value) == 2:
                new_range = tuple(date_range_value)
            else:
                new_range = (date_range_value, date_range_value)
            if new_range[0] > new_range[1]:
                st.error("Start date must be on or before end date.")
                return active_filters
            st.session_state["report_date_range"] = new_range
        st.session_state[state_key] = selected_values
        st.rerun()

    if reset_clicked:
        st.session_state[reset_pending_key] = True
        st.rerun()

    return active_filters


def sales_frames_from_records(sales, activities, targets):
    """Convert database records to DataFrames for the sales CRM."""
    sales_rows = []
    for row in sales:
        employee_name = row.employee_name.strip() if row.employee_name else row.owner
        sales_rows.append({
            "date": row.date,
            "deal_id": row.deal_id,
            "owner": row.owner,
            "employee_name": employee_name,
            "employee_code": row.employee_code or "",
            "employee_designation": row.employee_designation or "",
            "division": row.division or "",
            "zone": row.zone or "",
            "state": row.state or "",
            "city": row.city or "",
            "region": row.region or "",
            "client_type": row.client_type or "",
            "sub_type": row.sub_type or "",
            "customer": row.customer or "",
            "product": row.product or "",
            "channel": row.channel or "",
            "status": row.status or "",
            "revenue": row.revenue or 0,
        })

    activity_rows = [{
        "report_date": row.report_date,
        "owner": row.owner,
        "calls": row.calls,
        "meetings": row.meetings,
        "followups": row.followups,
        "proposals": row.proposals,
        "tasks_completed": row.tasks_completed,
        "tasks_pending": row.tasks_pending,
        "notes": row.notes,
    } for row in activities]

    target_rows = [{
        "owner": row.owner,
        "metric": row.metric,
        "target": row.target,
        "period_start": row.period_start,
        "period_end": row.period_end,
    } for row in targets]

    sales_df = pd.DataFrame(sales_rows)
    if not sales_df.empty:
        sales_df = add_opportunity_outcome(sales_df)

    activities_df = enrich_employee_dimensions(
        pd.DataFrame(activity_rows), "owner", sales_df
    )
    targets_df = enrich_employee_dimensions(
        pd.DataFrame(target_rows), "owner", sales_df
    )
    return sales_df, activities_df, targets_df


def enrich_employee_dimensions(frame, employee_column, sales_df):
    """Attach CRM employee dimensions to activity/target rows by employee identity."""
    result = frame.copy()
    dimensions = [
        "division", "zone", "state", "city", "employee_designation",
        "employee_name", "employee_code", "client_type", "sub_type",
        "region",
    ]
    if result.empty:
        for column in dimensions:
            if column not in result.columns:
                result[column] = pd.Series(dtype="object")
        return result
    if sales_df.empty or employee_column not in result.columns:
        for column in dimensions:
            if column not in result.columns:
                result[column] = ""
        return result

    lookup = {}
    for row in sales_df.to_dict(orient="records"):
        details = {column: row.get(column, "") for column in dimensions}
        keys = {
            str(row.get("owner") or "").strip(),
            str(row.get("employee_name") or "").strip(),
            str(row.get("employee_code") or "").strip(),
        }
        for key in keys - {""}:
            lookup.setdefault(key, details)

    for column in dimensions:
        if column not in result.columns:
            result[column] = result[employee_column].astype(str).str.strip().map(
                lambda key: lookup.get(key, {}).get(column, "")
            )
    return result


def target_actual(target_row, sales_df, activities_df):
    """Calculate an individual's actual result for a supported CRM target."""
    employee = str(target_row["owner"]).strip()
    metric = normalize_target_metric(target_row["metric"])

    if not sales_df.empty:
        employee_match = (
            sales_df.employee_name.astype(str).str.strip().eq(employee)
            | sales_df.owner.astype(str).str.strip().eq(employee)
            | sales_df.employee_code.astype(str).str.strip().eq(employee)
        )
        rep_sales = sales_df[employee_match]
    else:
        rep_sales = sales_df

    if not activities_df.empty:
        rep_activities = activities_df[
            activities_df.owner.astype(str).str.strip() == employee
        ]
    else:
        rep_activities = activities_df

    if metric in {"revenue", "deals"}:
        if rep_sales.empty or "opportunity_outcome" not in rep_sales.columns:
            return 0.0
        won = rep_sales[rep_sales.opportunity_outcome == "Won"]
        if metric == "revenue":
            return float(won.revenue.sum()) if not won.empty else 0.0
        return float(len(won))
    if metric == "opportunities":
        return float(len(rep_sales))
    if metric in {"calls", "meetings", "followups", "proposals", "tasks_completed", "tasks_pending"}:
        if rep_activities.empty or metric not in rep_activities.columns:
            return 0.0
        return float(rep_activities[metric].sum())
    return 0.0


render_html_fragment("sidebar_brand.html", container=st.sidebar)
st.sidebar.markdown(
    '<div class="sidebar-section-label">SALES WORKSPACE</div>',
    unsafe_allow_html=True,
)
page = st.sidebar.radio(
    "WORKSPACE",
    PAGES,
    label_visibility="collapsed",
    key="workspace_page",
)
st.sidebar.divider()
st.sidebar.caption("Sales CRM · Opportunities, customers and performance")

with get_session() as session:
    today = date.today()
    default_start = today.replace(day=1)
    if "report_date_range" not in st.session_state:
        st.session_state["report_date_range"] = (default_start, today)

    date_range = st.session_state.get("report_date_range", (default_start, today))
    if isinstance(date_range, (tuple, list)) and len(date_range) == 2:
        start_date, end_date = date_range
    else:
        start_date, end_date = default_start, today

    if start_date > end_date:
        st.sidebar.error("Start date must be before end date.")
        st.stop()

    sales = session.scalars(
        select(Sales).where(Sales.date >= start_date, Sales.date <= end_date)
    ).all()
    activities = session.scalars(
        select(Activity).where(
            Activity.report_date >= start_date,
            Activity.report_date <= end_date,
        )
    ).all()
    targets = session.scalars(
        select(Target).where(
            Target.period_start <= end_date,
            Target.period_end >= start_date,
        )
    ).all()
    purchase_order_records = session.scalars(select(PurchaseOrder)).all()
    purchase_order_dispatch_records = session.scalars(select(PurchaseOrderDispatch)).all()

    sales_df, activities_df, targets_df = sales_frames_from_records(
        sales, activities, targets
    )
    purchase_orders_df = purchase_orders_to_frame(purchase_order_records)
    po_dispatch_df = purchase_order_dispatch_to_frame(purchase_order_dispatch_records)

    st.title(page)
    st.caption("Sales CRM · Customer relationships, opportunities and sales execution")

    report_export_kind = None
    if page == "Reports":
        report_export_kind = st.selectbox(
            "Select Report",
            [
                "Sales Opportunities", "Sales Activities", "Sales Targets",
                "Purchase Order Register", "PO and Dispatch Report",
            ],
            key="report_export_dataset",
        )

    raw_frames = {
        "sales": sales_df,
        "activities": activities_df,
        "targets": targets_df,
        "purchase_orders": purchase_orders_df,
        "po_dispatch": po_dispatch_df,
    }

    if page != "Data Management":
        if page == "Reports":
            filter_context = f"Reports_{report_export_kind}"
            filter_specs = FILTERS_BY_REPORT_DATASET[report_export_kind]
        else:
            filter_context = page.replace(" ", "_")
            filter_specs = FILTERS_BY_PAGE.get(page, [])

        active_filters = render_filter_toolbar(
            filter_context,
            raw_frames,
            filter_specs,
            (start_date, end_date),
            default_start,
            today,
            include_date=not (
                page == "Purchase Orders"
                or (
                    page == "Reports"
                    and report_export_kind in {"Purchase Order Register", "PO and Dispatch Report"}
                )
            ),
        )
        filtered_frames = filter_frames(raw_frames, filter_specs, active_filters)
        sales_df = filtered_frames["sales"]
        activities_df = filtered_frames["activities"]
        targets_df = filtered_frames["targets"]
        purchase_orders_df = filtered_frames["purchase_orders"]
        po_dispatch_df = filtered_frames["po_dispatch"]

        if page == "Reports":
            if report_export_kind == "PO and Dispatch Report":
                report_sheets = {
                    "Purchase Orders": purchase_orders_df,
                    "Asset Dispatch": po_dispatch_df,
                }
            else:
                report_sheets = {
                    report_export_kind: {
                        "Sales Opportunities": sales_df,
                        "Sales Activities": activities_df,
                        "Sales Targets": targets_df,
                        "Purchase Order Register": purchase_orders_df,
                    }[report_export_kind]
                }
        else:
            report_sheets = {
                "Sales Overview": {
                    "Opportunities": sales_df,
                    "Activities": activities_df,
                    "Targets": targets_df,
                },
                "Opportunity Pipeline": {"Opportunities": sales_df},
                "Customer Accounts": {"Customer Accounts": sales_df},
                "Sales Performance": {"Sales Performance": sales_df},
                "Sales Activities": {"Sales Activities": activities_df},
                "Sales Targets": {"Sales Targets": targets_df},
                "Purchase Orders": {
                    "Purchase Orders": purchase_orders_df,
                    "Asset Dispatch": po_dispatch_df,
                },
            }.get(page, {})

        excel_data = build_excel_workbook(report_sheets) if report_sheets else None
        export_columns = st.columns([5.2, 1.15])
        with export_columns[1]:
            st.download_button(
                "📊 Excel",
                data=excel_data or b"",
                file_name=(
                    f"RevenueOS_{page.lower().replace(' ', '_')}_"
                    f"{start_date}_{end_date}.xlsx"
                ),
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                disabled=excel_data is None,
                use_container_width=True,
            )
        st.caption(
            f"Filtered records · Opportunities {len(sales_df):,} · "
            f"Activities {len(activities_df):,} · Targets {len(targets_df):,} · "
            f"Purchase orders {len(purchase_orders_df):,} · "
            f"Asset dispatch rows {len(po_dispatch_df):,}"
        )
    else:
        st.info(
            "Import your sales CRM opportunities and targets here. "
            "Sales activities can be entered in the Sales Activities page."
        )

    if page == "Purchase Orders":
        st.subheader("Purchase Order & Dispatch Register")
        st.caption(
            "Upload your PO workbook once. The app reads the Purchase Order, CPM and "
            "Assets PO dispatch Details sheets, then lets you retrieve a report by PO Number."
        )

        uploaded_po_file = st.file_uploader(
            "Upload Purchase Order / Cost Sheet Workbook (CSV or XLSX)",
            type=["csv", "xlsx"],
            key="purchase_order_file",
        )
        if uploaded_po_file is not None:
            try:
                source = read_purchase_order_workbook(uploaded_po_file)
                normalized_po_frames = []
                po_validation_errors = []
                source_counts = []
                for source_sheet, source_frame in source["po_sheets"]:
                    normalized_po = normalize_purchase_order_columns(
                        source_frame, source_sheet=source_sheet
                    )
                    if "po_number" in normalized_po.columns:
                        normalized_po = normalized_po.loc[
                            normalized_po.po_number.astype(str).str.strip().ne("")
                        ].copy()
                    clean_po, errors = validate_purchase_order_frame(normalized_po)
                    if errors:
                        po_validation_errors.extend(
                            [f"{source_sheet}: {error}" for error in errors]
                        )
                    else:
                        normalized_po_frames.append(clean_po)
                        source_counts.append((source_sheet, len(clean_po)))

                clean_dispatch = pd.DataFrame(columns=DISPATCH_COLUMNS)
                if source["dispatch_sheet"] is not None:
                    dispatch_sheet, dispatch_raw = source["dispatch_sheet"]
                    normalized_dispatch = normalize_dispatch_columns(dispatch_raw)
                    if "po_number" in normalized_dispatch.columns:
                        normalized_dispatch = normalized_dispatch.loc[
                            normalized_dispatch.po_number.astype(str).str.strip().ne("")
                        ].copy()
                    clean_dispatch, dispatch_errors = validate_dispatch_frame(
                        normalized_dispatch
                    )
                    po_validation_errors.extend(
                        [f"{dispatch_sheet}: {error}" for error in dispatch_errors]
                    )

                total_po_rows = sum(len(frame) for frame in normalized_po_frames)
                total_dispatch_rows = len(clean_dispatch)
                st.markdown("**Workbook import preview**")
                preview_metrics = st.columns(3)
                preview_metrics[0].metric("PO / CPM rows", f"{total_po_rows:,}")
                preview_metrics[1].metric("Asset dispatch rows", f"{total_dispatch_rows:,}")
                preview_metrics[2].metric(
                    "Ignored sheets", f"{len(source['ignored_sheets']):,}"
                )

                for source_sheet, count in source_counts:
                    st.caption(f"{source_sheet}: {count:,} PO rows")
                if source["ignored_sheets"]:
                    st.caption(
                        "Other sheets not used for PO lookup: "
                        + ", ".join(source["ignored_sheets"])
                    )

                for frame in normalized_po_frames:
                    preview_columns = [column for column in PO_COLUMNS if column in frame.columns]
                    st.dataframe(
                        frame[preview_columns].head(8).rename(columns=PO_LABELS),
                        use_container_width=True,
                        hide_index=True,
                    )
                if not clean_dispatch.empty:
                    dispatch_preview = clean_dispatch[DISPATCH_COLUMNS].head(8).rename(
                        columns=DISPATCH_LABELS
                    )
                    st.caption("Asset dispatch preview")
                    st.dataframe(
                        dispatch_preview,
                        use_container_width=True,
                        hide_index=True,
                    )

                if po_validation_errors:
                    st.error("Correct these workbook validation issues before importing:")
                    for error in po_validation_errors:
                        st.write("• " + error)
                elif total_po_rows == 0 and total_dispatch_rows == 0:
                    st.error("No PO or asset dispatch rows with a PO Number were found.")
                else:
                    st.success(
                        f"Ready to import {total_po_rows:,} PO rows and "
                        f"{total_dispatch_rows:,} asset dispatch rows."
                    )
                    st.warning(
                        "Import appends rows. Re-uploading the same workbook will create "
                        "duplicates; do not import the same file twice."
                    )
                    if st.button(
                        "Import PO & Dispatch Records",
                        type="primary",
                        key="import_purchase_orders",
                    ):
                        try:
                            imported_po = 0
                            for frame in normalized_po_frames:
                                imported_po += create_purchase_orders(session, frame)
                            imported_dispatch = create_purchase_order_dispatch_records(
                                session, clean_dispatch
                            )
                            session.commit()
                            st.success(
                                f"Imported {imported_po:,} PO rows and "
                                f"{imported_dispatch:,} asset dispatch rows."
                            )
                            st.rerun()
                        except Exception as exc:
                            session.rollback()
                            st.error(f"Purchase order import failed: {exc}")
            except Exception as exc:
                st.error(f"Could not read the purchase order workbook: {exc}")

        template = purchase_order_template()
        template_xlsx = build_excel_workbook({"Purchase Orders": template})
        template_columns = st.columns([1, 1, 4])
        with template_columns[0]:
            st.download_button(
                "Download CSV Template",
                template.to_csv(index=False).encode("utf-8"),
                file_name="purchase_order_template.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with template_columns[1]:
            st.download_button(
                "Download Excel Template",
                template_xlsx,
                file_name="purchase_order_template.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )

        st.subheader("Find a Purchase Order")
        with st.form("purchase_order_lookup_form"):
            lookup_columns = st.columns([5, 1])
            lookup_input = lookup_columns[0].text_input(
                "Enter PO Number or Logistics Vendor PO Number",
                placeholder="Example: 4800014763 or 4300000826",
                key="purchase_order_lookup_input",
            )
            find_po_clicked = lookup_columns[1].form_submit_button(
                "Find PO", type="primary", use_container_width=True
            )
        if find_po_clicked:
            st.session_state["active_po_lookup"] = lookup_input.strip()
        lookup_number = str(st.session_state.get("active_po_lookup", "")).strip()

        if not purchase_orders_df.empty or not po_dispatch_df.empty:
            po_view = purchase_orders_df.copy()
            dispatch_view = po_dispatch_df.copy()

            if lookup_number:
                lookup_key = lookup_number.casefold()
                po_match = po_view.po_number.astype(str).str.strip().str.casefold().eq(
                    lookup_key
                ) if not po_view.empty else pd.Series(dtype=bool)
                dispatch_po_match = (
                    dispatch_view.po_number.astype(str).str.strip().str.casefold().eq(lookup_key)
                    if not dispatch_view.empty else pd.Series(dtype=bool)
                )
                dispatch_logistics_match = (
                    dispatch_view.logistics_po_number.astype(str).str.strip().str.casefold().eq(
                        lookup_key
                    )
                    if not dispatch_view.empty else pd.Series(dtype=bool)
                )
                dispatch_match = dispatch_po_match | dispatch_logistics_match
                matched_dispatch = dispatch_view.loc[dispatch_match].copy()

                # When the query is a logistics PO number, show its related asset PO
                # and look up any PO-register row with that original asset PO number.
                related_po_numbers = set(
                    matched_dispatch.po_number.astype(str).str.strip().tolist()
                ) if not matched_dispatch.empty else set()
                related_po_match = (
                    po_view.po_number.astype(str).str.strip().isin(related_po_numbers)
                    if related_po_numbers and not po_view.empty
                    else pd.Series(False, index=po_view.index)
                )
                matched_po = po_view.loc[po_match | related_po_match].copy()

                # Narrow the register and downloads to this exact PO lookup result.
                po_view = matched_po.copy()
                dispatch_view = matched_dispatch.copy()

                st.markdown(f"**PO lookup: {lookup_number}**")
                if matched_po.empty and matched_dispatch.empty:
                    st.warning(
                        "No matching PO Number was found in the Purchase Order, CPM or "
                        "Assets PO dispatch Details sheets."
                    )
                else:
                    summary_cols = st.columns(4)
                    summary_cols[0].metric("PO Register Rows", f"{len(matched_po):,}")
                    summary_cols[1].metric(
                        "PO Value (with GST)",
                        money(float(matched_po.total_amount_with_gst.sum()))
                        if not matched_po.empty else money(0),
                    )
                    summary_cols[2].metric(
                        "Invoice Amount",
                        money(float(matched_po.invoice_amount.sum()))
                        if not matched_po.empty else money(0),
                    )
                    summary_cols[3].metric("Dispatch / Store Rows", f"{len(matched_dispatch):,}")

                    if not matched_po.empty:
                        for label, column in (
                            ("PO Status", "po_status"),
                            ("Payment Status", "payment_status"),
                            ("Due Status", "due_status"),
                        ):
                            statuses = sorted({
                                str(value).strip()
                                for value in matched_po[column].dropna().tolist()
                                if str(value).strip()
                            })
                            st.write(f"**{label}:** {', '.join(statuses) if statuses else 'Not recorded'}")
                        st.subheader("Purchase Order / Invoice Details")
                        matched_po_display = matched_po[PO_COLUMNS].rename(columns=PO_LABELS)
                        st.dataframe(
                            matched_po_display,
                            use_container_width=True,
                            hide_index=True,
                        )
                    else:
                        st.info(
                            "This number is recorded in the asset dispatch sheet, but no "
                            "matching parent PO row exists in the Purchase Order or CPM sheets."
                        )

                    if not matched_dispatch.empty:
                        st.subheader("Asset & Logistics Dispatch Details")
                        st.caption(
                            "Rows are matched by Asset PO Number or Logistics Vendor PO Number."
                        )
                        st.dataframe(
                            matched_dispatch[DISPATCH_COLUMNS].rename(columns=DISPATCH_LABELS),
                            use_container_width=True,
                            hide_index=True,
                        )
                    elif not matched_po.empty:
                        st.info(
                            "No asset-dispatch row in the uploaded workbook references this "
                            "same PO Number or its logistics PO number."
                        )

            else:
                st.caption(
                    "Enter a PO Number above to retrieve its PO status, payment status, "
                    "invoice rows and any matching asset/logistics dispatch details."
                )

            # Register summary and PO-wise status grid.
            po_count = po_view.po_number.nunique() if not po_view.empty else 0
            po_total = (
                float(po_view.total_amount_with_gst.sum()) if not po_view.empty else 0.0
            )
            invoice_total = float(po_view.invoice_amount.sum()) if not po_view.empty else 0.0
            payment_due_count = (
                int(po_view.due_status.astype(str).str.casefold().eq("payment due").sum())
                if not po_view.empty else 0
            )
            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Purchase Orders", f"{po_count:,}")
            k2.metric("PO Value (with GST)", money(po_total))
            k3.metric("Invoice Amount", money(invoice_total))
            k4.metric("Marked Payment Due", f"{payment_due_count:,}")

            if not po_view.empty:
                status_summary = (
                    po_view.groupby("po_number", as_index=False)
                    .agg(
                        vendor=("vendor_name", "first"),
                        po_date=("po_date", "first"),
                        po_status=("po_status", lambda x: ", ".join(sorted({str(v) for v in x if str(v).strip()}))),
                        payment_status=("payment_status", lambda x: ", ".join(sorted({str(v) for v in x if str(v).strip()}))),
                        due_status=("due_status", lambda x: ", ".join(sorted({str(v) for v in x if str(v).strip()}))),
                        total_value=("total_amount_with_gst", "sum"),
                        invoice_amount=("invoice_amount", "sum"),
                        invoice_rows=("invoice_no", "count"),
                        source_sheets=("source_sheet", lambda x: ", ".join(sorted({str(v) for v in x if str(v).strip()}))),
                    )
                    .sort_values("po_date", ascending=False)
                )
                st.subheader("PO-wise Status Register")
                st.dataframe(status_summary, use_container_width=True, hide_index=True)

            if not dispatch_view.empty:
                st.subheader("Asset Dispatch Register")
                st.dataframe(
                    dispatch_view[DISPATCH_COLUMNS].rename(columns=DISPATCH_LABELS),
                    use_container_width=True,
                    hide_index=True,
                )

            filtered_export = build_excel_workbook({
                "Purchase Orders": po_view[PO_COLUMNS] if not po_view.empty else pd.DataFrame(columns=PO_COLUMNS),
                "Asset Dispatch": dispatch_view[DISPATCH_COLUMNS] if not dispatch_view.empty else pd.DataFrame(columns=DISPATCH_COLUMNS),
            })
            st.download_button(
                "Download PO & Dispatch Report (Excel)",
                filtered_export,
                file_name="purchase_order_dispatch_report.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        else:
            st.info(
                "No purchase order records have been imported yet. Upload the full PO / "
                "cost sheet workbook above to populate the register."
            )

    elif page == "Sales Overview":
        won = sales_df[sales_df.opportunity_outcome == "Won"] if not sales_df.empty else sales_df
        lost = sales_df[sales_df.opportunity_outcome == "Lost"] if not sales_df.empty else sales_df
        open_deals = sales_df[sales_df.opportunity_outcome == "Open"] if not sales_df.empty else sales_df
        closed_count = len(won) + len(lost)
        win_rate = safe_div(len(won), closed_count) * 100
        customers_count = sales_df.customer.replace("", pd.NA).nunique() if not sales_df.empty else 0
        open_value = float(open_deals.revenue.sum()) if not open_deals.empty else 0.0
        closed_revenue = float(won.revenue.sum()) if not won.empty else 0.0

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Closed-Won Revenue", money(closed_revenue))
        k2.metric("Open Pipeline Value", money(open_value))
        k3.metric("Open Opportunities", f"{len(open_deals):,}")
        k4.metric("Win Rate", f"{win_rate:.1f}%" if closed_count else "—")

        k5, k6, k7, k8 = st.columns(4)
        k5.metric("Won Deals", f"{len(won):,}")
        k6.metric("Lost Deals", f"{len(lost):,}")
        k7.metric("Customer Accounts", f"{customers_count:,}")
        k8.metric("Total Opportunities", f"{len(sales_df):,}")

        st.subheader("Sales Overview")
        left, right = st.columns(2)
        with left:
            if not won.empty:
                revenue_trend = (
                    won.groupby("date", as_index=False)
                    .revenue.sum()
                    .sort_values("date")
                )
                st.plotly_chart(
                    px.line(
                        revenue_trend,
                        x="date",
                        y="revenue",
                        markers=True,
                        title="Closed-Won Revenue Trend",
                    ),
                    use_container_width=True,
                )
            else:
                st.info("Closed-won sales will appear here when CRM records are imported.")
        with right:
            if not sales_df.empty:
                stage_summary = (
                    sales_df.groupby("status", dropna=False)
                    .agg(opportunities=("deal_id", "count"), value=("revenue", "sum"))
                    .reset_index()
                    .sort_values("value", ascending=False)
                )
                stage_summary["status"] = stage_summary.status.replace("", "Unspecified")
                st.plotly_chart(
                    px.bar(
                        stage_summary,
                        x="status",
                        y="value",
                        title="Pipeline Value by Opportunity Stage",
                        labels={"status": "CRM Stage", "value": "Opportunity Value"},
                    ),
                    use_container_width=True,
                )
            else:
                st.info("Import opportunities to see the pipeline by stage.")

        st.subheader("Salesperson Performance")
        if not sales_df.empty:
            rep_summary = (
                sales_df.groupby("employee_name", dropna=False)
                .agg(
                    opportunities=("deal_id", "count"),
                    won_revenue=("revenue", lambda values: float(
                        values[sales_df.loc[values.index, "opportunity_outcome"] == "Won"].sum()
                    )),
                )
                .reset_index()
                .sort_values("won_revenue", ascending=False)
            )
            st.plotly_chart(
                px.bar(
                    rep_summary.head(12),
                    x="employee_name",
                    y="won_revenue",
                    title="Closed-Won Revenue by Salesperson",
                    labels={"employee_name": "Salesperson", "won_revenue": "Closed-Won Revenue"},
                ),
                use_container_width=True,
            )

        target_revenue = (
            targets_df.loc[targets_df.metric.str.casefold().eq("revenue"), "target"].sum()
            if not targets_df.empty else 0
        )
        if target_revenue:
            attainment = safe_div(closed_revenue, target_revenue)
            st.progress(
                min(float(attainment), 1.0),
                text=(
                    f"Revenue target attainment: {money(closed_revenue)} / "
                    f"{money(target_revenue)} ({attainment:.1%})"
                ),
            )

    elif page == "Opportunity Pipeline":
        st.subheader("Opportunity Pipeline")
        won = sales_df[sales_df.opportunity_outcome == "Won"] if not sales_df.empty else sales_df
        lost = sales_df[sales_df.opportunity_outcome == "Lost"] if not sales_df.empty else sales_df
        open_deals = sales_df[sales_df.opportunity_outcome == "Open"] if not sales_df.empty else sales_df
        a, b, c, d = st.columns(4)
        a.metric("Open Pipeline", money(open_deals.revenue.sum()) if not open_deals.empty else money(0))
        b.metric("Open Deals", f"{len(open_deals):,}")
        c.metric("Closed Won", f"{len(won):,}")
        d.metric("Closed Lost", f"{len(lost):,}")

        if sales_df.empty:
            st.info("No opportunities match the selected filters.")
        else:
            left, right = st.columns(2)
            with left:
                stages = sales_df.groupby("status", dropna=False).size().reset_index(name="deals")
                stages["status"] = stages.status.replace("", "Unspecified")
                st.plotly_chart(
                    px.funnel(stages, x="deals", y="status", title="Opportunities by CRM Stage"),
                    use_container_width=True,
                )
            with right:
                stage_value = (
                    sales_df.groupby("status", dropna=False).revenue.sum()
                    .reset_index().sort_values("revenue", ascending=False)
                )
                stage_value["status"] = stage_value.status.replace("", "Unspecified")
                st.plotly_chart(
                    px.bar(
                        stage_value, x="status", y="revenue",
                        title="Opportunity Value by Stage",
                        labels={"status": "CRM Stage", "revenue": "Opportunity Value"},
                    ),
                    use_container_width=True,
                )

            display_columns = [
                "date", "deal_id", "customer", "employee_name", "employee_code",
                "division", "zone", "state", "city", "client_type", "sub_type",
                "product", "status", "revenue",
            ]
            st.dataframe(
                sales_df[display_columns].sort_values("date", ascending=False),
                use_container_width=True,
                hide_index=True,
            )

    elif page == "Customer Accounts":
        st.subheader("Customer Account Portfolio")
        if sales_df.empty:
            st.info("No customer records match the selected filters.")
        else:
            accounts = sales_df.copy()
            accounts["customer"] = accounts.customer.astype("string").fillna("").str.strip()
            accounts.loc[accounts.customer.eq(""), "customer"] = "Unassigned Customer"
            accounts["closed_won_revenue"] = accounts.revenue.where(
                accounts.opportunity_outcome == "Won", 0
            )
            accounts["open_pipeline"] = accounts.revenue.where(
                accounts.opportunity_outcome == "Open", 0
            )
            accounts["won_deals"] = (accounts.opportunity_outcome == "Won").astype(int)
            customers = (
                accounts.groupby("customer", as_index=False)
                .agg(
                    opportunities=("deal_id", "count"),
                    won_deals=("won_deals", "sum"),
                    closed_won_revenue=("closed_won_revenue", "sum"),
                    open_pipeline=("open_pipeline", "sum"),
                    last_sales_date=("date", "max"),
                    salespeople=("employee_name", lambda values: ", ".join(
                        sorted({str(value).strip() for value in values if str(value).strip()})
                    )),
                    division=("division", "first"),
                    zone=("zone", "first"),
                    state=("state", "first"),
                    city=("city", "first"),
                    client_type=("client_type", "first"),
                    sub_type=("sub_type", "first"),
                )
                .sort_values("closed_won_revenue", ascending=False)
            )
            a, b, c = st.columns(3)
            a.metric("Customer Accounts", f"{customers.customer.nunique():,}")
            b.metric("Closed-Won Revenue", money(customers.closed_won_revenue.sum()))
            c.metric("Open Customer Pipeline", money(customers.open_pipeline.sum()))
            st.plotly_chart(
                px.bar(
                    customers.head(15).sort_values("closed_won_revenue"),
                    x="closed_won_revenue",
                    y="customer",
                    orientation="h",
                    title="Top Customer Accounts by Closed-Won Revenue",
                    labels={"customer": "Customer", "closed_won_revenue": "Closed-Won Revenue"},
                ),
                use_container_width=True,
            )
            st.dataframe(customers, use_container_width=True, hide_index=True)

    elif page == "Sales Performance":
        st.subheader("Salesperson Performance")
        if sales_df.empty:
            st.info("No sales records match the selected filters.")
        else:
            score = sales_df.copy()
            score["won_revenue"] = score.revenue.where(score.opportunity_outcome == "Won", 0)
            score["open_pipeline"] = score.revenue.where(score.opportunity_outcome == "Open", 0)
            score["won_count"] = (score.opportunity_outcome == "Won").astype(int)
            score["lost_count"] = (score.opportunity_outcome == "Lost").astype(int)
            reps = (
                score.groupby("employee_name", as_index=False)
                .agg(
                    opportunities=("deal_id", "count"),
                    won_deals=("won_count", "sum"),
                    lost_deals=("lost_count", "sum"),
                    closed_won_revenue=("won_revenue", "sum"),
                    open_pipeline=("open_pipeline", "sum"),
                    employee_code=("employee_code", "first"),
                    designation=("employee_designation", "first"),
                    division=("division", "first"),
                    zone=("zone", "first"),
                )
            )
            reps["win_rate_pct"] = reps.apply(
                lambda row: safe_div(row.won_deals, row.won_deals + row.lost_deals) * 100,
                axis=1,
            )
            reps = reps.sort_values("closed_won_revenue", ascending=False)
            a, b, c, d = st.columns(4)
            a.metric("Salespeople", f"{reps.employee_name.nunique():,}")
            a2 = int(reps.won_deals.sum())
            b.metric("Won Deals", f"{a2:,}")
            c.metric("Closed-Won Revenue", money(reps.closed_won_revenue.sum()))
            d.metric("Open Pipeline", money(reps.open_pipeline.sum()))
            left, right = st.columns(2)
            with left:
                st.plotly_chart(
                    px.bar(
                        reps.head(15),
                        x="employee_name",
                        y="closed_won_revenue",
                        title="Closed-Won Revenue by Salesperson",
                        labels={"employee_name": "Salesperson", "closed_won_revenue": "Revenue"},
                    ),
                    use_container_width=True,
                )
            with right:
                st.plotly_chart(
                    px.bar(
                        reps.sort_values("win_rate_pct", ascending=False).head(15),
                        x="employee_name",
                        y="win_rate_pct",
                        title="Win Rate by Salesperson",
                        labels={"employee_name": "Salesperson", "win_rate_pct": "Win Rate (%)"},
                    ),
                    use_container_width=True,
                )
            st.dataframe(reps, use_container_width=True, hide_index=True)

    elif page == "Sales Activities":
        st.subheader("Sales Activity Reporting")
        rep_options = sorted(
            set(sales_df.employee_name.dropna().astype(str).str.strip())
            if not sales_df.empty else set()
        )
        rep_options = [name for name in rep_options if name]
        default_rep = user["username"]
        if default_rep not in rep_options:
            rep_options.insert(0, default_rep)

        with st.form("daily_sales_activity"):
            left, right = st.columns(2)
            report_date = left.date_input("Activity Date", today)
            owner = right.selectbox(
                "Salesperson",
                rep_options or [default_rep],
                index=rep_options.index(default_rep) if default_rep in rep_options else 0,
            )
            x1, x2, x3 = st.columns(3)
            calls = x1.number_input("Calls Completed", min_value=0, step=1)
            meetings = x2.number_input("Meetings Completed", min_value=0, step=1)
            followups = x3.number_input("Follow-ups Completed", min_value=0, step=1)
            x4, x5, x6 = st.columns(3)
            proposals = x4.number_input("Proposals Sent", min_value=0, step=1)
            tasks_completed = x5.number_input("Tasks Completed", min_value=0, step=1)
            tasks_pending = x6.number_input("Tasks Pending", min_value=0, step=1)
            notes = st.text_area("Customer discussions, commitments and next actions")
            submitted = st.form_submit_button("Save Sales Activity", type="primary")
            if submitted:
                session.add(Activity(
                    report_date=report_date,
                    owner=owner,
                    calls=int(calls),
                    meetings=int(meetings),
                    followups=int(followups),
                    proposals=int(proposals),
                    tasks_completed=int(tasks_completed),
                    tasks_pending=int(tasks_pending),
                    notes=notes,
                ))
                session.commit()
                st.success("Sales activity saved.")
                st.rerun()

        if not activities_df.empty:
            a, b, c, d = st.columns(4)
            a.metric("Calls", f"{int(activities_df.calls.sum()):,}")
            b.metric("Meetings", f"{int(activities_df.meetings.sum()):,}")
            c.metric("Follow-ups", f"{int(activities_df.followups.sum()):,}")
            d.metric("Proposals", f"{int(activities_df.proposals.sum()):,}")
            st.subheader("Sales Team Activity Log")
            st.dataframe(
                activities_df.sort_values("report_date", ascending=False),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No activity records for this period. Add the first sales activity above.")

    elif page == "Sales Targets":
        st.subheader("Sales Targets and Achievement")
        supported_metrics = {
            "revenue", "deals", "opportunities", "calls", "meetings",
            "followups", "proposals", "tasks_completed", "tasks_pending",
        }
        if not targets_df.empty:
            metric_keys = targets_df.metric.map(normalize_target_metric)
            ignored = targets_df.loc[~metric_keys.isin(supported_metrics)]
            targets_view = targets_df.loc[metric_keys.isin(supported_metrics)].copy()
        else:
            ignored = targets_df
            targets_view = targets_df

        if targets_view.empty:
            st.info(
                "No supported sales targets configured. Supported metrics: Revenue, Deals, "
                "Opportunities, Calls, Meetings, Follow-ups, Proposals and Tasks."
            )
        else:
            targets_view["actual"] = targets_view.apply(
                lambda row: target_actual(row, sales_df, activities_df), axis=1
            )
            targets_view["achievement_pct"] = targets_view.apply(
                lambda row: safe_div(row.actual, row.target) * 100, axis=1
            )
            targets_view["gap"] = targets_view.target - targets_view.actual
            a, b, c = st.columns(3)
            a.metric("Target Records", f"{len(targets_view):,}")
            b.metric("Targets Achieved", f"{int((targets_view.achievement_pct >= 100).sum()):,}")
            c.metric(
                "Average Achievement",
                f"{targets_view.achievement_pct.mean():.1f}%",
            )
            st.dataframe(targets_view, use_container_width=True, hide_index=True)
            st.plotly_chart(
                px.bar(
                    targets_view,
                    x="owner",
                    y="achievement_pct",
                    color="metric",
                    barmode="group",
                    title="Sales Target Achievement by Employee",
                    labels={"owner": "Employee", "achievement_pct": "Achievement (%)"},
                ),
                use_container_width=True,
            )
        if not ignored.empty:
            st.warning(
                "Some target records use metrics not supported by the sales CRM view. "
                "Update those metric names to a supported sales or activity metric."
            )

    elif page == "Reports":
        st.subheader("Sales CRM Report Center")
        report_frames = {
            "Sales Opportunities": sales_df,
            "Sales Activities": activities_df,
            "Sales Targets": targets_df,
            "Purchase Order Register": purchase_orders_df,
            "PO and Dispatch Report": purchase_orders_df,
        }
        selected_report = report_frames[report_export_kind]
        st.dataframe(selected_report, use_container_width=True, hide_index=True)
        if report_export_kind == "PO and Dispatch Report":
            st.subheader("Related Asset Dispatch Rows")
            st.dataframe(po_dispatch_df, use_container_width=True, hide_index=True)
        st.download_button(
            "Download CSV",
            selected_report.to_csv(index=False).encode("utf-8"),
            file_name=(
                f"{report_export_kind.lower().replace(' ', '_')}_"
                f"{start_date}_{end_date}.csv"
            ),
            mime="text/csv",
            disabled=selected_report.empty,
        )

    elif page == "Data Management":
        st.subheader("Sales CRM Data Management")
        st.caption(
            "Import opportunities and sales targets. Division, geography, employee and client "
            "dimensions are optional columns and will populate the filter dropdowns when supplied."
        )
        dataset = st.selectbox("Select Data Type", ["Sales Opportunities", "Sales Targets"])
        dataset_key = "Sales" if dataset == "Sales Opportunities" else "Targets"
        uploaded = st.file_uploader("Upload CSV or Excel", type=["csv", "xlsx"])
        templates = {
            "Sales": [
                "date", "deal_id", "owner", "employee_name", "employee_code",
                "employee_designation", "division", "zone", "state", "city",
                "region", "client_type", "sub_type", "customer", "product",
                "channel", "status", "revenue",
            ],
            "Targets": ["owner", "metric", "target", "period_start", "period_end"],
        }
        st.caption("Required columns: " + ", ".join(
            ["date", "deal_id", "owner", "status", "revenue"]
            if dataset_key == "Sales"
            else templates["Targets"]
        ))
        st.caption("Download a matching import template below before preparing your CRM export.")

        if uploaded:
            try:
                raw = read_upload(uploaded)
                st.write("File Preview")
                st.dataframe(raw.head(10), use_container_width=True)
                normalized = normalize_columns(raw, dataset_key)
                clean, errors = validate_frame(dataset_key, normalized)
                if errors:
                    st.error("Validation issues:")
                    for error in errors:
                        st.write("• " + error)
                else:
                    st.success(f"{len(clean):,} valid rows ready to import.")
                    if st.button("Import CRM Records", type="primary"):
                        count = import_records(session, dataset_key, clean)
                        session.commit()
                        st.success(f"Imported {count:,} records.")
                        st.rerun()
            except Exception as exc:
                st.error(f"Could not read file: {exc}")

        st.divider()
        st.subheader("Download CRM Templates")
        for name, columns in templates.items():
            template = pd.DataFrame(columns=columns)
            st.download_button(
                f"Download {name} Template",
                template.to_csv(index=False).encode("utf-8"),
                file_name=f"{name.lower()}_crm_template.csv",
                mime="text/csv",
            )

st.sidebar.divider()
if st.sidebar.button("Sign out", use_container_width=True):
    st.session_state.clear()
    st.rerun()
st.sidebar.button("📥 Import File", use_container_width=True, on_click=open_import_page)
st.sidebar.caption("RevenueOS · Sales CRM")
