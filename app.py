import hmac
from html import escape

import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import date
from sqlalchemy import select
from database.db import init_db, get_session, Sales, Lead, Campaign, Activity, Target
from utils.auth import verify_password
from utils.data import read_upload, normalize_columns, validate_frame, import_records
from utils.metrics import safe_div, money
from utils.reporting import apply_column_filter, build_excel_workbook

from pathlib import Path

st.set_page_config(page_title="RevenueOS | Sales & Marketing Intelligence", page_icon="📊", layout="wide")


ASSETS_DIR = Path(__file__).resolve().parent / "assets"


def load_custom_styles():
    """Load the shared RevenueOS CSS theme from the assets directory."""
    css = (ASSETS_DIR / "style.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def render_html_fragment(filename, container=None, **values):
    """Render an escaped HTML template in the main area or a supplied Streamlit container."""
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
    """Require the single Admin account configured in private Streamlit Secrets."""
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
        return st.session_state.get("user", {"username": str(auth["username"]), "name": "Admin"})

    render_html_fragment("login_header.html")
    st.subheader("Welcome back")
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary", use_container_width=True)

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
            signed_in_user = {"username": str(auth["username"]), "name": "Admin"}
            st.session_state["authenticated"] = True
            st.session_state["user"] = signed_in_user
            st.rerun()
        st.error("Invalid username or password.")

    st.stop()


user = require_login()
init_db()
pages = ["Executive Overview", "Sales Analytics", "Lead Management", "Marketing Analytics", "Campaign Analysis", "Customer & Revenue", "Targets", "Daily Execution", "Reports", "Data Management"]

def open_import_page():
    st.session_state["workspace_page"] = "Data Management"


FILTERS_BY_PAGE = {
    "Executive Overview": [
        ("owner", "Employee / owner", (("sales", "owner"), ("leads", "owner"), ("activities", "owner"), ("targets", "owner"))),
        ("region", "Region", (("sales", "region"), ("leads", "region"))),
        ("product", "Product", (("sales", "product"),)),
        ("customer", "Customer", (("sales", "customer"),)),
        ("sales_status", "Sales status", (("sales", "status"),)),
        ("lead_source", "Lead source", (("leads", "source"),)),
        ("lead_status", "Lead status", (("leads", "status"),)),
        ("campaign", "Campaign", (("campaigns", "campaign"),)),
        ("marketing_channel", "Marketing channel", (("campaigns", "channel"),)),
        ("target_metric", "Target metric", (("targets", "metric"),)),
    ],
    "Sales Analytics": [
        ("owner", "Employee / owner", (("sales", "owner"),)),
        ("region", "Region", (("sales", "region"),)),
        ("product", "Product", (("sales", "product"),)),
        ("customer", "Customer", (("sales", "customer"),)),
        ("sales_status", "Deal status", (("sales", "status"),)),
        ("sales_channel", "Sales channel", (("sales", "channel"),)),
    ],
    "Lead Management": [
        ("owner", "Employee / owner", (("leads", "owner"),)),
        ("region", "Region", (("leads", "region"),)),
        ("lead_source", "Lead source", (("leads", "source"),)),
        ("lead_status", "Lead status", (("leads", "status"),)),
    ],
    "Marketing Analytics": [
        ("campaign", "Campaign", (("campaigns", "campaign"),)),
        ("marketing_channel", "Marketing channel", (("campaigns", "channel"),)),
    ],
    "Campaign Analysis": [
        ("campaign", "Campaign", (("campaigns", "campaign"),)),
        ("marketing_channel", "Marketing channel", (("campaigns", "channel"),)),
    ],
    "Customer & Revenue": [
        ("customer", "Customer", (("sales", "customer"),)),
        ("owner", "Employee / owner", (("sales", "owner"),)),
        ("region", "Region", (("sales", "region"),)),
        ("product", "Product", (("sales", "product"),)),
        ("sales_channel", "Sales channel", (("sales", "channel"),)),
    ],
    "Targets": [
        ("owner", "Employee / owner", (("targets", "owner"),)),
        ("target_metric", "Target metric", (("targets", "metric"),)),
    ],
    "Daily Execution": [
        ("owner", "Employee / owner", (("activities", "owner"),)),
    ],
}

FILTERS_BY_REPORT_DATASET = {
    "Sales": FILTERS_BY_PAGE["Sales Analytics"],
    "Leads": FILTERS_BY_PAGE["Lead Management"],
    "Campaigns": FILTERS_BY_PAGE["Campaign Analysis"],
    "Daily Activities": FILTERS_BY_PAGE["Daily Execution"],
    "Targets": FILTERS_BY_PAGE["Targets"],
}


def filter_options(frames, targets):
    """Build dropdown options from real, nonblank values in the relevant datasets."""
    values = set()
    for frame_name, column in targets:
        frame = frames.get(frame_name, pd.DataFrame())
        if column not in frame.columns:
            continue
        series = frame[column].dropna().astype(str).str.strip()
        values.update(value for value in series.tolist() if value and value.lower() != "nan")
    return ["All", *sorted(values, key=str.casefold)]


def filter_frames(frames, specs, selections):
    """Apply the active report selections to every relevant DataFrame."""
    filtered = {name: frame.copy() for name, frame in frames.items()}
    for key, _label, targets in specs:
        selected = selections.get(key, "All")
        if selected == "All":
            continue
        for frame_name, column in targets:
            filtered[frame_name] = apply_column_filter(filtered[frame_name], column, selected)
    return filtered


def render_filter_toolbar(context, frames, specs, current_date_range, default_start, today):
    """Render screenshot-style date and dropdown filters with an explicit View Report action."""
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
        st.markdown('<div class="report-filter-heading">REPORT FILTERS</div>', unsafe_allow_html=True)
        st.caption("Choose the fields you want to narrow down, then select View Report.")
        with st.form(f"report_filter_form_{context}"):
            controls = [("date", None, None, None)]
            controls.extend(("select", key, label, targets) for key, label, targets in specs)

            for row_start in range(0, len(controls), 6):
                row_columns = st.columns(6, gap="medium")
                for offset, item in enumerate(controls[row_start:row_start + 6]):
                    kind, key, label, targets = item
                    with row_columns[offset]:
                        if kind == "date":
                            date_range_value = st.date_input(
                                "Select date range",
                                value=current_date_range,
                                key="reporting_date_range_picker",
                            )
                        else:
                            options = filter_options(frames, targets)
                            widget_key = f"report_filter_{context}_{key}"
                            if widget_key in st.session_state and st.session_state[widget_key] not in options:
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

            action_columns = st.columns([1.35, 1.35, 5.3])
            with action_columns[0]:
                view_clicked = st.form_submit_button(
                    "View Report", type="primary", use_container_width=True
                )
            with action_columns[1]:
                reset_clicked = st.form_submit_button(
                    "Reset Filters", use_container_width=True
                )

    if view_clicked:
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


render_html_fragment("sidebar_brand.html", container=st.sidebar)
st.sidebar.markdown('<div class="sidebar-section-label">WORKSPACE NAVIGATION</div>', unsafe_allow_html=True)
page = st.sidebar.radio("WORKSPACE", pages, label_visibility="collapsed", key="workspace_page")
st.sidebar.divider()
st.sidebar.caption("Shared analytics workspace")
st.sidebar.caption("Data is filtered by the selected reporting period.")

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

    sales_q = select(Sales).where(Sales.date >= start_date, Sales.date <= end_date)
    leads_q = select(Lead).where(Lead.created_at >= start_date, Lead.created_at <= end_date)
    campaigns_q = select(Campaign).where(Campaign.date >= start_date, Campaign.date <= end_date)
    activities_q = select(Activity).where(Activity.report_date >= start_date, Activity.report_date <= end_date)
    targets_q = select(Target).where(Target.period_start <= end_date, Target.period_end >= start_date)
    sales = session.scalars(sales_q).all()
    leads = session.scalars(leads_q).all()
    campaigns = session.scalars(campaigns_q).all()
    activities = session.scalars(activities_q).all()
    targets = session.scalars(targets_q).all()

    sales_df = pd.DataFrame([{"date":x.date,"owner":x.owner,"region":x.region,"product":x.product,"channel":x.channel,"customer":x.customer,"deal_id":x.deal_id,"status":x.status,"revenue":x.revenue} for x in sales])
    leads_df = pd.DataFrame([{"created_at":x.created_at,"owner":x.owner,"source":x.source,"region":x.region,"status":x.status,"lead_id":x.lead_id} for x in leads])
    campaigns_df = pd.DataFrame([{"date":x.date,"campaign":x.campaign,"channel":x.channel,"spend":x.spend,"impressions":x.impressions,"clicks":x.clicks,"leads":x.leads,"conversions":x.conversions,"attributed_revenue":x.attributed_revenue} for x in campaigns])
    activities_df = pd.DataFrame([{"report_date":x.report_date,"owner":x.owner,"calls":x.calls,"meetings":x.meetings,"followups":x.followups,"proposals":x.proposals,"tasks_completed":x.tasks_completed,"tasks_pending":x.tasks_pending,"notes":x.notes} for x in activities])
    targets_df = pd.DataFrame([{"owner":x.owner,"metric":x.metric,"target":x.target,"period_start":x.period_start,"period_end":x.period_end} for x in targets])

    render_html_fragment("page_context.html", start_date=f"{start_date:%d %b %Y}", end_date=f"{end_date:%d %b %Y}")
    st.title(page)
    st.caption("Sales, marketing and operational performance · Signed in as Admin")

    report_export_kind = None
    if page == "Reports":
        report_export_kind = st.selectbox(
            "Dataset to export",
            ["Sales", "Leads", "Campaigns", "Daily Activities", "Targets"],
            key="report_export_dataset",
        )

    raw_frames = {
        "sales": sales_df,
        "leads": leads_df,
        "campaigns": campaigns_df,
        "activities": activities_df,
        "targets": targets_df,
    }
    if page != "Data Management":
        if page == "Reports":
            filter_context = f"Reports_{report_export_kind}"
            filter_specs = FILTERS_BY_REPORT_DATASET[report_export_kind]
        else:
            filter_context = page.replace(" ", "_").replace("&", "and")
            filter_specs = FILTERS_BY_PAGE.get(page, [])

        active_filters = render_filter_toolbar(
            filter_context,
            raw_frames,
            filter_specs,
            (start_date, end_date),
            default_start,
            today,
        )
        filtered_frames = filter_frames(raw_frames, filter_specs, active_filters)
        sales_df = filtered_frames["sales"]
        leads_df = filtered_frames["leads"]
        campaigns_df = filtered_frames["campaigns"]
        activities_df = filtered_frames["activities"]
        targets_df = filtered_frames["targets"]

        if page == "Reports":
            report_sheets = {report_export_kind: {
                "Sales": sales_df,
                "Leads": leads_df,
                "Campaigns": campaigns_df,
                "Daily Activities": activities_df,
                "Targets": targets_df,
            }[report_export_kind]}
        else:
            report_sheets = {
                "Executive Overview": {
                    "Sales": sales_df, "Leads": leads_df, "Campaigns": campaigns_df,
                    "Activities": activities_df, "Targets": targets_df,
                },
                "Sales Analytics": {"Sales": sales_df},
                "Lead Management": {"Leads": leads_df},
                "Marketing Analytics": {"Campaigns": campaigns_df},
                "Campaign Analysis": {"Campaigns": campaigns_df},
                "Customer & Revenue": {"Sales": sales_df},
                "Targets": {"Targets": targets_df, "Sales": sales_df, "Leads": leads_df},
                "Daily Execution": {"Activities": activities_df},
            }.get(page, {})
        excel_data = build_excel_workbook(report_sheets) if report_sheets else None
        export_columns = st.columns([5.2, 1.15])
        with export_columns[1]:
            st.download_button(
                "📊 Excel",
                data=excel_data or b"",
                file_name=f"RevenueOS_{page.lower().replace(' ', '_').replace('&', 'and')}_{start_date}_{end_date}.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                disabled=excel_data is None,
                use_container_width=True,
            )
        row_counts = [len(frame) for frame in filtered_frames.values()]
        st.caption(
            f"Applied filters · Sales {len(sales_df):,} · Leads {len(leads_df):,} · "
            f"Campaigns {len(campaigns_df):,} · Activities {len(activities_df):,} · Targets {len(targets_df):,}"
        )
    else:
        st.info("Use the upload tools below to add or validate records. Report filters are available on the analytics pages.")

    if page == "Executive Overview":
        revenue = sales_df.loc[sales_df.status.str.lower().isin(["won","closed won","closed-won"]), "revenue"].sum() if not sales_df.empty else 0
        deals = int(sales_df.status.str.lower().isin(["won","closed won","closed-won"]).sum()) if not sales_df.empty else 0
        lead_count = len(leads_df)
        qualified = int(leads_df.status.str.lower().isin(["qualified","proposal","negotiation","won","converted"]).sum()) if not leads_df.empty else 0
        spend = campaigns_df.spend.sum() if not campaigns_df.empty else 0
        customers = sales_df.loc[sales_df.status.str.lower().isin(["won","closed won","closed-won"]), "customer"].nunique() if not sales_df.empty else 0
        target_revenue = targets_df.loc[targets_df.metric.str.lower().eq("revenue"), "target"].sum() if not targets_df.empty else 0
        cac = safe_div(spend, customers)
        romi = safe_div((campaigns_df.attributed_revenue.sum() - spend), spend) * 100 if not campaigns_df.empty else 0
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("Closed revenue", money(revenue))
        c2.metric("Closed deals", f"{deals:,}")
        c3.metric("Leads generated", f"{lead_count:,}")
        c4.metric("Qualified leads", f"{qualified:,}")
        c5,c6,c7,c8 = st.columns(4)
        c5.metric("Customers acquired", f"{customers:,}")
        c6.metric("Marketing spend", money(spend))
        c7.metric("CAC", money(cac) if customers else "—")
        c8.metric("Marketing ROMI", f"{romi:.1f}%" if spend else "—")
        st.subheader("Performance snapshot")
        left,right = st.columns(2)
        with left:
            if not sales_df.empty:
                daily = sales_df[sales_df.status.str.lower().isin(["won","closed won","closed-won"])].groupby("date",as_index=False).revenue.sum()
                st.plotly_chart(px.line(daily,x="date",y="revenue",markers=True,title="Closed revenue trend"),use_container_width=True)
            else: st.info("Upload sales records to see revenue trends.")
        with right:
            if not leads_df.empty:
                funnel = leads_df.status.fillna("Unknown").value_counts().rename_axis("stage").reset_index(name="leads")
                st.plotly_chart(px.funnel(funnel,x="leads",y="stage",title="Lead stage distribution"),use_container_width=True)
            else: st.info("Upload lead records to see the funnel.")
        st.subheader("Target attainment")
        if target_revenue:
            st.progress(min(float(revenue/target_revenue),1.0), text=f"Revenue target: {money(revenue)} / {money(target_revenue)} ({revenue/target_revenue:.1%})")
        else: st.info("Add a Revenue target in Target Management to show attainment.")
        st.subheader("Data quality")
        st.write(f"Sales rows: {len(sales_df):,} · Lead rows: {len(leads_df):,} · Campaign rows: {len(campaigns_df):,}")

    elif page == "Sales Analytics":
        st.subheader("Sales performance")
        if sales_df.empty: st.info("No sales data for this period. Upload a sales CSV/XLSX from Data Management.")
        else:
            view = sales_df.copy()
            won = view[view.status.str.lower().isin(["won","closed won","closed-won"])]
            a,b,c,d = st.columns(4)
            a.metric("Revenue", money(won.revenue.sum()))
            b.metric("Won deals", f"{len(won):,}")
            c.metric("Average deal size", money(won.revenue.mean()) if len(won) else "—")
            d.metric("Win rate", f"{safe_div(len(won),len(view)):.1%}" if len(view) else "—")
            l,r = st.columns(2)
            with l:
                by_owner = won.groupby("owner",as_index=False).revenue.sum().sort_values("revenue",ascending=False)
                st.plotly_chart(px.bar(by_owner,x="owner",y="revenue",title="Closed revenue by salesperson"),use_container_width=True)
            with r:
                by_region = won.groupby("region",as_index=False).revenue.sum().sort_values("revenue",ascending=False)
                st.plotly_chart(px.bar(by_region,x="region",y="revenue",title="Closed revenue by region"),use_container_width=True)
            st.dataframe(view.sort_values("date",ascending=False),use_container_width=True,hide_index=True)

    elif page == "Lead Management":
        st.subheader("Lead funnel and pipeline")
        if leads_df.empty: st.info("No lead data available for this period.")
        else:
            a,b,c = st.columns(3)
            a.metric("Total leads",len(leads_df))
            q = leads_df.status.str.lower().isin(["qualified","proposal","negotiation","won","converted"]).sum()
            b.metric("Qualified leads",int(q))
            cv = leads_df.status.str.lower().isin(["won","converted"]).sum()
            c.metric("Lead conversion",f"{safe_div(cv,len(leads_df)):.1%}")
            l,r=st.columns(2)
            with l: st.plotly_chart(px.funnel(leads_df.status.fillna("Unknown").value_counts().rename_axis("stage").reset_index(name="count"),x="count",y="stage",title="Lead funnel"),use_container_width=True)
            with r: st.plotly_chart(px.bar(leads_df.groupby("source",as_index=False).size(),x="source",y="size",title="Leads by source"),use_container_width=True)
            st.dataframe(leads_df.sort_values("created_at",ascending=False),use_container_width=True,hide_index=True)

    elif page in ["Marketing Analytics","Campaign Analysis"]:
        st.subheader("Marketing performance")
        if campaigns_df.empty: st.info("No campaign data available. Upload campaign data from Data Management.")
        else:
            spend=campaigns_df.spend.sum(); clicks=campaigns_df.clicks.sum(); impr=campaigns_df.impressions.sum(); m_leads=campaigns_df.leads.sum(); attributed=campaigns_df.attributed_revenue.sum()
            a,b,c,d,e=st.columns(5)
            a.metric("Spend",money(spend)); b.metric("Impressions",f"{impr:,.0f}"); c.metric("CTR",f"{safe_div(clicks,impr):.2%}"); d.metric("CPL",money(safe_div(spend,m_leads)) if m_leads else "—"); e.metric("Attributed revenue",money(attributed))
            campaigns_df["ROMI %"] = campaigns_df.apply(lambda x: safe_div(x.attributed_revenue-x.spend,x.spend)*100,axis=1)
            l,r=st.columns(2)
            with l: st.plotly_chart(px.bar(campaigns_df.groupby("channel",as_index=False).agg(spend=("spend","sum"),revenue=("attributed_revenue","sum")),x="channel",y=["spend","revenue"],barmode="group",title="Spend vs attributed revenue by channel"),use_container_width=True)
            with r: st.plotly_chart(px.bar(campaigns_df.groupby("campaign",as_index=False).spend.sum().sort_values("spend",ascending=False),x="campaign",y="spend",title="Campaign spend"),use_container_width=True)
            st.dataframe(campaigns_df.sort_values("ROMI %",ascending=False),use_container_width=True,hide_index=True)

    elif page == "Customer & Revenue":
        st.subheader("Customer and revenue analysis")
        if sales_df.empty: st.info("Upload sales data to enable customer analytics.")
        else:
            won=sales_df[sales_df.status.str.lower().isin(["won","closed won","closed-won"])]
            customers=won.groupby("customer",as_index=False).agg(revenue=("revenue","sum"),orders=("deal_id","nunique"))
            customers["segment"]=customers.orders.apply(lambda n:"Repeat" if n>1 else "One-time")
            a,b,c=st.columns(3); a.metric("Unique customers",customers.customer.nunique()); b.metric("Repeat customers",int((customers.segment=="Repeat").sum())); c.metric("Revenue",money(won.revenue.sum()))
            l,r=st.columns(2)
            with l: st.plotly_chart(px.bar(customers.sort_values("revenue",ascending=False).head(15),x="customer",y="revenue",title="Top customers by revenue"),use_container_width=True)
            with r: st.plotly_chart(px.pie(customers,names="segment",values="revenue",title="Revenue by customer type"),use_container_width=True)
            st.dataframe(customers.sort_values("revenue",ascending=False),use_container_width=True,hide_index=True)

    elif page == "Targets":
        st.subheader("Target achievement")
        if targets_df.empty:
            st.info("No targets configured. Add targets in Data Management.")
        else:
            won_sales = sales_df[sales_df.status.str.lower().isin(["won", "closed won", "closed-won"])] if not sales_df.empty else sales_df

            def target_actual(target_row):
                owner = str(target_row["owner"]).strip()
                metric = str(target_row["metric"]).strip().lower()
                if metric == "revenue":
                    data = won_sales[won_sales.owner.astype(str) == owner]
                    return float(data.revenue.sum()) if not data.empty else 0.0
                if metric == "deals":
                    data = won_sales[won_sales.owner.astype(str) == owner]
                    return int(len(data))
                if metric == "leads":
                    data = leads_df[leads_df.owner.astype(str) == owner]
                    return int(len(data))
                return 0.0

            targets_df["actual"] = targets_df.apply(target_actual, axis=1)
            targets_df["achievement_pct"] = targets_df.apply(lambda row: safe_div(row.actual, row.target) * 100, axis=1)
            targets_df["gap"] = targets_df.target - targets_df.actual
            st.dataframe(targets_df, use_container_width=True, hide_index=True)
            st.plotly_chart(
                px.bar(targets_df, x="owner", y="achievement_pct", color="metric", barmode="group", title="Achievement by owner and metric"),
                use_container_width=True,
            )

    elif page == "Daily Execution":
        st.subheader("Daily activity reporting")
        with st.form("daily_activity"):
            d1,d2=st.columns(2)
            report_date=d1.date_input("Report date",today)
            owner=d2.text_input("Employee username",value=user["username"])
            x1,x2,x3=st.columns(3)
            calls=x1.number_input("Calls completed",min_value=0,step=1)
            meetings=x2.number_input("Meetings completed",min_value=0,step=1)
            followups=x3.number_input("Follow-ups completed",min_value=0,step=1)
            x4,x5,x6=st.columns(3)
            proposals=x4.number_input("Proposals sent",min_value=0,step=1)
            tasks_completed=x5.number_input("Tasks completed",min_value=0,step=1)
            tasks_pending=x6.number_input("Tasks pending",min_value=0,step=1)
            notes=st.text_area("Challenges and next actions")
            submitted=st.form_submit_button("Submit daily report",type="primary")
            if submitted:
                session.add(Activity(report_date=report_date,owner=owner,calls=int(calls),meetings=int(meetings),followups=int(followups),proposals=int(proposals),tasks_completed=int(tasks_completed),tasks_pending=int(tasks_pending),notes=notes))
                session.commit()
                st.success("Daily report saved.")
        if not activities_df.empty:
            st.subheader("Submitted activity")
            st.dataframe(activities_df.sort_values("report_date",ascending=False),use_container_width=True,hide_index=True)

    elif page == "Reports":
        st.subheader("Report center")
        st.write("Download the currently filtered records for the selected reporting period.")
        mapping={"Sales":sales_df,"Leads":leads_df,"Campaigns":campaigns_df,"Daily Activities":activities_df,"Targets":targets_df}
        df=mapping[report_export_kind]
        st.dataframe(df,use_container_width=True,hide_index=True)
        st.download_button("Download CSV",df.to_csv(index=False).encode("utf-8"),file_name=f"{report_export_kind.lower().replace(' ','_')}_{start_date}_{end_date}.csv",mime="text/csv",disabled=df.empty)

    elif page == "Data Management":
        st.subheader("Upload and manage data")
        st.warning("Use the provided templates. Uploads are appended after validation; duplicate business IDs are rejected. Back up your database before bulk imports.")
        dataset=st.selectbox("Dataset",["Sales","Leads","Campaigns","Targets"])
        uploaded=st.file_uploader("Upload CSV or Excel",type=["csv","xlsx"])
        templates={
            "Sales":["date","deal_id","owner","region","product","channel","customer","status","revenue"],
            "Leads":["created_at","lead_id","owner","source","region","status"],
            "Campaigns":["date","campaign","channel","spend","impressions","clicks","leads","conversions","attributed_revenue"],
            "Targets":["owner","metric","target","period_start","period_end"],
        }
        st.caption("Required columns: "+", ".join(templates[dataset]))
        if uploaded:
            try:
                raw=read_upload(uploaded)
                st.write("File preview")
                st.dataframe(raw.head(10),use_container_width=True)
                normalized=normalize_columns(raw, dataset)
                clean,errors=validate_frame(dataset,normalized)
                if errors:
                    st.error("Validation issues:")
                    for error in errors: st.write("• "+error)
                else:
                    st.success(f"{len(clean)} valid rows ready to import.")
                    if st.button("Import validated records",type="primary"):
                        count=import_records(session,dataset,clean)
                        session.commit()
                        st.success(f"Imported {count} records.")
                        st.rerun()
            except Exception as exc:
                st.error(f"Could not read file: {exc}")
        st.divider()
        st.subheader("Data templates")
        for name, cols in templates.items():
            sample=pd.DataFrame(columns=cols)
            st.download_button(f"Download {name} template",sample.to_csv(index=False).encode(),file_name=f"{name.lower()}_template.csv",mime="text/csv")

st.sidebar.divider()
if st.sidebar.button("Sign out", use_container_width=True):
    st.session_state.clear()
    st.rerun()
st.sidebar.button("📥 Import File", use_container_width=True, on_click=open_import_page)
st.sidebar.caption("RevenueOS · Internal business reporting")
