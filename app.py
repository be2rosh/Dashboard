import streamlit as st
import pandas as pd
import plotly.express as px
from datetime import date, timedelta
from sqlalchemy import select, func
from database.db import init_db, get_session, Sales, Lead, Campaign, Activity, Target
from utils.auth import login
from utils.data import read_upload, normalize_columns, validate_frame, import_records
from utils.metrics import safe_div, pct_change, money

st.set_page_config(page_title="Sales & Marketing Intelligence", page_icon="📊", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 1.25rem; padding-bottom: 2rem; max-width: 1600px;}
[data-testid="stMetric"] {background: var(--secondary-background-color); padding: 14px 16px; border-radius: 12px; border: 1px solid rgba(128,128,128,.15);}
[data-testid="stSidebar"] {border-right: 1px solid rgba(128,128,128,.18);}
h1, h2, h3 {letter-spacing: -.025em;}
.small-note {color: #7b8492; font-size: .85rem;}
</style>
""", unsafe_allow_html=True)

init_db()
user = login()
if not user:
    st.stop()

role = user["role"]
allowed = {
    "Admin": ["Executive Overview", "Sales Analytics", "Lead Management", "Marketing Analytics", "Campaign Analysis", "Customer & Revenue", "Targets", "Daily Execution", "Reports", "Data Management"],
    "Manager": ["Executive Overview", "Sales Analytics", "Lead Management", "Marketing Analytics", "Campaign Analysis", "Customer & Revenue", "Targets", "Daily Execution", "Reports"],
    "Sales": ["Executive Overview", "Sales Analytics", "Lead Management", "Targets", "Daily Execution", "Reports"],
    "Marketing": ["Executive Overview", "Marketing Analytics", "Campaign Analysis", "Targets", "Daily Execution", "Reports"],
}
pages = allowed.get(role, ["Executive Overview"])
st.sidebar.title("📊 RevenueOS")
st.sidebar.caption("Sales & Marketing Intelligence")
st.sidebar.markdown(f"**{user['name']}**  ·  {role}")
if st.sidebar.button("Sign out", use_container_width=True):
    st.session_state.clear()
    st.rerun()
page = st.sidebar.radio("WORKSPACE", pages, label_visibility="collapsed")
st.sidebar.divider()
st.sidebar.caption("Shared analytics workspace")
st.sidebar.caption("Data is filtered by the selected reporting period.")

with get_session() as session:
    today = date.today()
    default_start = today.replace(day=1)
    st.sidebar.subheader("Global filters")
    date_range = st.sidebar.date_input("Reporting period", value=(default_start, today))
    if isinstance(date_range, tuple) and len(date_range) == 2:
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
    if role == "Sales":
        sales_q = sales_q.where(Sales.owner == user["username"])
        leads_q = leads_q.where(Lead.owner == user["username"])
        activities_q = activities_q.where(Activity.owner == user["username"])
        targets_q = targets_q.where(Target.owner == user["username"])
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

    st.title(page)
    st.caption(f"{start_date:%d %b %Y} — {end_date:%d %b %Y}  |  Signed in as {user['name']}")

    if page == "Executive Overview":
        revenue = sales_df.loc[sales_df.status.str.lower().isin(["won","closed won","closed-won"]), "revenue"].sum() if not sales_df.empty else 0
        deals = int(sales_df.status.str.lower().isin(["won","closed won","closed-won"]).sum()) if not sales_df.empty else 0
        lead_count = len(leads_df)
        qualified = int(leads_df.status.str.lower().isin(["qualified","proposal","negotiation","won","converted"]).sum()) if not leads_df.empty else 0
        conversions = int(leads_df.status.str.lower().isin(["won","converted"]).sum()) if not leads_df.empty else deals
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
            status_filter = st.multiselect("Deal status", sorted(sales_df.status.dropna().unique()), default=sorted(sales_df.status.dropna().unique()))
            owner_filter = st.multiselect("Sales owner", sorted(sales_df.owner.dropna().unique()), default=sorted(sales_df.owner.dropna().unique()))
            view = sales_df[sales_df.status.isin(status_filter) & sales_df.owner.isin(owner_filter)]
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
            spend=campaigns_df.spend.sum(); clicks=campaigns_df.clicks.sum(); impr=campaigns_df.impressions.sum(); m_leads=campaigns_df.leads.sum(); conv=campaigns_df.conversions.sum(); attributed=campaigns_df.attributed_revenue.sum()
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
        if targets_df.empty: st.info("No targets configured. Add targets in Data Management.")
        else:
            actuals = {"revenue": sales_df[sales_df.status.str.lower().isin(["won","closed won","closed-won"])].revenue.sum() if not sales_df.empty else 0,
                       "deals": int(sales_df.status.str.lower().isin(["won","closed won","closed-won"]).sum()) if not sales_df.empty else 0,
                       "leads": len(leads_df)}
            targets_df["actual"] = targets_df.metric.str.lower().map(actuals).fillna(0)
            targets_df["achievement_pct"] = targets_df.apply(lambda x:safe_div(x.actual,x.target)*100,axis=1)
            targets_df["gap"] = targets_df.target-targets_df.actual
            st.dataframe(targets_df,use_container_width=True,hide_index=True)
            st.plotly_chart(px.bar(targets_df,x="owner",y="achievement_pct",color="metric",barmode="group",title="Achievement by owner and metric"),use_container_width=True)

    elif page == "Daily Execution":
        st.subheader("Daily activity reporting")
        with st.form("daily_activity"):
            d1,d2=st.columns(2)
            report_date=d1.date_input("Report date",today)
            owner=d2.text_input("Employee username",value=user["username"],disabled=(role!="Admin"))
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
                if role!="Admin": owner=user["username"]
                session.add(Activity(report_date=report_date,owner=owner,calls=int(calls),meetings=int(meetings),followups=int(followups),proposals=int(proposals),tasks_completed=int(tasks_completed),tasks_pending=int(tasks_pending),notes=notes))
                session.commit()
                st.success("Daily report saved.")
        if not activities_df.empty:
            st.subheader("Submitted activity")
            st.dataframe(activities_df.sort_values("report_date",ascending=False),use_container_width=True,hide_index=True)

    elif page == "Reports":
        st.subheader("Report center")
        st.write("Download the currently filtered records. Exports inherit your access permissions and reporting period.")
        export_kind=st.selectbox("Choose dataset",["Sales","Leads","Campaigns","Daily Activities","Targets"])
        mapping={"Sales":sales_df,"Leads":leads_df,"Campaigns":campaigns_df,"Daily Activities":activities_df,"Targets":targets_df}
        df=mapping[export_kind]
        st.dataframe(df,use_container_width=True,hide_index=True)
        st.download_button("Download CSV",df.to_csv(index=False).encode("utf-8"),file_name=f"{export_kind.lower().replace(' ','_')}_{start_date}_{end_date}.csv",mime="text/csv",disabled=df.empty)

    elif page == "Data Management":
        if role != "Admin":
            st.error("Administrator access is required.")
            st.stop()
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
                normalized=normalize_columns(raw)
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
st.sidebar.caption("RevenueOS · Internal business reporting")
