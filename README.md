# RevenueOS — Sales & Marketing Intelligence Dashboard

A Streamlit application for sales, marketing, lead, target and daily execution reporting.

## Access model

This version intentionally has **no application login, authentication, or role-based authorization**. Anyone who can reach the deployed app can access every dashboard section, view the connected database data, upload records, and use Data Management.

**Do not deploy this version publicly or use it with confidential/customer data.** Restrict access at the hosting/network layer or restore authentication before production use.

## Features

- Executive KPI overview, sales analytics, lead funnel, campaign analytics, customer revenue, targets, daily activity and CSV exports.
- CSV/XLSX import with validation and preview.
- Date range filtering.
- PostgreSQL support for shared hosted deployments; SQLite is for local development only.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

For local SQLite storage, no user secrets are required. A database URL can be supplied through `DATABASE_URL` or Streamlit's `[database].url` secret.

## Deploy

1. Configure a persistent PostgreSQL database for hosted deployments.
2. Deploy `app.py` through your Streamlit hosting provider.
3. Configure the database URL in the hosting environment.
4. Because the app has no internal access controls, enforce access restrictions outside the app before exposing it to anyone.

## Import templates

Use Data Management to download CSV templates. Dates should be `YYYY-MM-DD`.

- Sales: `date, deal_id, owner, region, product, channel, customer, status, revenue`
- Leads: `created_at, lead_id, owner, source, region, status`
- Campaigns: `date, campaign, channel, spend, impressions, clicks, leads, conversions, attributed_revenue`
- Targets: `owner, metric, target, period_start, period_end`

## Operational notes

- SQLite on hosted ephemeral filesystems is not reliable persistent shared storage; use PostgreSQL for a team deployment.
- The importer appends records. Sales and leads enforce unique business IDs; campaign and target imports currently append.
- ROMI requires a consistent attribution model and reporting window.
- CAC is simplified as campaign spend divided by acquired customers; use fully loaded acquisition costs for finance-grade CAC.

## Project structure

```text
sales_marketing_intelligence/
├── app.py
├── database/db.py
├── utils/data.py
├── utils/metrics.py
├── requirements.txt
├── README.md
├── .gitignore
└── sample_data/
```
