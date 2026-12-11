import pandas as pd
from datetime import date
from database.db import Sales, Lead, Campaign, Target

ALIASES={
 "date":["date","sale_date","closed_date","campaign_date"],
 "created_at":["created_at","lead_date","created_date"],
 "period_start":["period_start","start_date"],
 "period_end":["period_end","end_date"],
 "deal_id":["deal_id","sale_id","opportunity_id","id"],
 "lead_id":["lead_id","id"],
 "owner":["owner","salesperson","employee","assigned_to","username"],
 "region":["region","territory","location"],
 "product":["product","service","sku"],
 "channel":["channel","source_channel","marketing_channel"],
 "customer":["customer","account","client"],
 "status":["status","stage","deal_status"],
 "revenue":["revenue","amount","deal_value","sales_amount"],
 "source":["source","lead_source"],
 "campaign":["campaign","campaign_name"],
 "spend":["spend","cost","marketing_spend"],
 "impressions":["impressions","views"],
 "clicks":["clicks"],
 "leads":["leads","leads_generated"],
 "conversions":["conversions","purchases"],
 "attributed_revenue":["attributed_revenue","conversion_revenue"],
 "metric":["metric","target_metric"],
 "target":["target","target_value"]
}
REQUIRED={
 "Sales":["date","deal_id","owner","status","revenue"],
 "Leads":["created_at","lead_id","status"],
 "Campaigns":["date","campaign","channel","spend","impressions","clicks","leads","conversions","attributed_revenue"],
 "Targets":["owner","metric","target","period_start","period_end"]
}
def read_upload(file):
    if file.name.lower().endswith(".csv"): return pd.read_csv(file)
    return pd.read_excel(file)

def normalize_columns(df):
    df=df.copy()
    df.columns=[str(c).strip().lower().replace(" ","_") for c in df.columns]
    rename={}
    for canonical,aliases in ALIASES.items():
        for alias in aliases:
            if alias in df.columns:
                rename[alias]=canonical
                break
    return df.rename(columns=rename)

def validate_frame(dataset,df):
    errors=[]
    missing=[c for c in REQUIRED[dataset] if c not in df.columns]
    if missing: return df,[f"Missing required columns: {', '.join(missing)}"]
    out=df.copy()
    date_cols={"Sales":["date"],"Leads":["created_at"],"Campaigns":["date"],"Targets":["period_start","period_end"]}[dataset]
    for col in date_cols:
        out[col]=pd.to_datetime(out[col],errors="coerce").dt.date
        if out[col].isna().any(): errors.append(f"{col} contains invalid or blank dates.")
    numeric={"Sales":["revenue"],"Campaigns":["spend","impressions","clicks","leads","conversions","attributed_revenue"],"Targets":["target"]}.get(dataset,[])
    for col in numeric:
        out[col]=pd.to_numeric(out[col],errors="coerce")
        if out[col].isna().any(): errors.append(f"{col} contains missing or non-numeric values.")
        elif (out[col]<0).any(): errors.append(f"{col} cannot contain negative values.")
    if dataset in ["Sales","Leads"] and out[{"Sales":"deal_id","Leads":"lead_id"}[dataset]].duplicated().any():
        errors.append("Duplicate IDs found within the uploaded file.")
    if dataset=="Targets" and (out.period_start>out.period_end).any(): errors.append("Target period start must be on or before end.")
    return out,errors

def import_records(session,dataset,df):
    model={"Sales":Sales,"Leads":Lead,"Campaigns":Campaign,"Targets":Target}[dataset]
    count=0
    for _,r in df.iterrows():
        data={k:(None if pd.isna(v) else v) for k,v in r.to_dict().items()}
        if dataset=="Sales":
            obj=Sales(deal_id=str(data["deal_id"]),date=data["date"],owner=str(data["owner"]),region=str(data.get("region") or ""),product=str(data.get("product") or ""),channel=str(data.get("channel") or ""),customer=str(data.get("customer") or ""),status=str(data["status"]),revenue=float(data["revenue"]))
        elif dataset=="Leads":
            obj=Lead(lead_id=str(data["lead_id"]),created_at=data["created_at"],owner=str(data.get("owner") or ""),source=str(data.get("source") or ""),region=str(data.get("region") or ""),status=str(data["status"]))
        elif dataset=="Campaigns":
            obj=Campaign(campaign=str(data["campaign"]),date=data["date"],channel=str(data["channel"]),spend=float(data["spend"]),impressions=int(data["impressions"]),clicks=int(data["clicks"]),leads=int(data["leads"]),conversions=int(data["conversions"]),attributed_revenue=float(data["attributed_revenue"]))
        else:
            obj=Target(owner=str(data["owner"]),metric=str(data["metric"]),target=float(data["target"]),period_start=data["period_start"],period_end=data["period_end"])
        session.add(obj)
        try:
            session.flush()
            count+=1
        except Exception:
            session.rollback()
            raise ValueError("A record conflicts with an existing unique ID or database constraint. No further rows were imported.")
    return count
