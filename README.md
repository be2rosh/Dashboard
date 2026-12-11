# RevenueOS — Sales & Marketing Intelligence Dashboard

A Streamlit application for sales, marketing, lead, target and daily execution reporting.

## Access model

The dashboard requires a single **Admin** login. Credentials are read from Streamlit Secrets and are not stored in this repository. After signing in, the Admin account can access every dashboard section, including Data Management. The password is verified using PBKDF2-HMAC-SHA256.

Configure these values in your private Streamlit Secrets:

```toml
[auth]
username = "Admin"
password_salt = "<base64 salt>"
password_hash = "<base64 PBKDF2 hash>"
iterations = 600000
```

Never commit real credentials, salts, password hashes, or `.streamlit/secrets.toml` to GitHub.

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

Configure both the `[auth]` credentials and database URL in Streamlit Secrets before starting the app. A database URL can also be supplied through `DATABASE_URL`.

## Deploy

1. Configure a persistent PostgreSQL database for hosted deployments.
2. Deploy `app.py` through your Streamlit hosting provider.
3. Add the `[auth]` section and database URL in the app's private Streamlit Secrets settings.
4. Keep those secrets out of GitHub.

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
