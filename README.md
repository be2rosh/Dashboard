# RevenueOS — Sales & Marketing Intelligence Dashboard

A Streamlit application for B2B/B2C sales, marketing, lead, target and daily execution reporting. Built for a 10–30 person team, with role-based page access and shared PostgreSQL storage.

## Features

- Executive KPI overview, sales analytics, lead funnel, campaign analytics, customer revenue, targets, daily activity, CSV exports.
- CSV/XLSX import with validation and preview.
- Roles: Admin, Manager, Sales, Marketing.
- Date range filtering.
- PostgreSQL support for shared hosted deployments; SQLite is for local development only.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Create `.streamlit/secrets.toml`:

```toml
[database]
url = "sqlite:///revenueos_local.db"

[users.admin]
name = "Workspace Admin"
role = "Admin"
password_hash = "$2b$12$REPLACE_WITH_BCRYPT_HASH"

[users.manager]
name = "Sales Manager"
role = "Manager"
password_hash = "$2b$12$REPLACE_WITH_BCRYPT_HASH"
```

Generate a bcrypt hash:

```bash
python -c "import bcrypt; print(bcrypt.hashpw(b'ChangeThisPassword!', bcrypt.gensalt()).decode())"
```

Repeat for each user. Supported roles: `Admin`, `Manager`, `Sales`, `Marketing`.

Start:

```bash
streamlit run app.py
```

## Deploy on Streamlit Community Cloud

1. Push this project to a **private GitHub repository**.
2. Create a persistent PostgreSQL database with a managed provider.
3. In Streamlit Community Cloud, connect GitHub and deploy `app.py`.
4. In app settings → Secrets, add the TOML secrets above, replacing the database URL and password hashes.
5. Keep `.streamlit/secrets.toml`, database files, real customer data, and credentials out of Git.
6. Share the Streamlit HTTPS URL only with authorized users and test every role.

Example hosted secrets:

```toml
[database]
url = "postgresql://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require"

[users.admin]
name = "Workspace Admin"
role = "Admin"
password_hash = "$2b$12$..."

[users.manager]
name = "Sales Manager"
role = "Manager"
password_hash = "$2b$12$..."

[users.sales01]
name = "Sales Executive 01"
role = "Sales"
password_hash = "$2b$12$..."

[users.marketing01]
name = "Marketing Executive 01"
role = "Marketing"
password_hash = "$2b$12$..."
```

## Import templates

Use Data Management (Admin only) to download CSV templates. Dates should be `YYYY-MM-DD`. Sales statuses should use `Won`, `Lost`, `Open`, or another consistent pipeline stage. Lead stages should be consistent, e.g. `New`, `Contacted`, `Qualified`, `Proposal`, `Negotiation`, `Won`, `Lost`.

### Sales columns
`date, deal_id, owner, region, product, channel, customer, status, revenue`

### Leads columns
`created_at, lead_id, owner, source, region, status`

### Campaigns columns
`date, campaign, channel, spend, impressions, clicks, leads, conversions, attributed_revenue`

### Targets columns
`owner, metric, target, period_start, period_end`

Target metric names currently supported in attainment view: `revenue`, `deals`, `leads`.

## Important production notes

- SQLite on Streamlit Community Cloud is not reliable persistent shared storage. Use PostgreSQL for the team.
- Page-level roles are a starting point, not a complete enterprise identity system. Before handling sensitive data, add SSO/MFA, audit logs, row-level database authorization, backups, retention policies, and security review.
- The current Sales role is scoped to records owned by the logged-in username. Managers and Admins can see organization-level records. Marketing role has marketing page access; validate your internal data visibility policy before launch.
- The initial importer appends data and enforces unique IDs for sales and leads. Campaign and target imports currently append; add stable campaign/target IDs and deduplication rules before frequent repeated uploads.
- ROMI is only meaningful when attributed revenue and marketing spend use a consistent attribution model and reporting window.
- CAC shown here is simplified as campaign spend divided by acquired customers; use fully loaded acquisition costs for finance-grade CAC.
- This starter does not yet implement scheduled email reports, CRM/Ads API integrations, audit logs, row-level security, or automated forecasting.

## Project structure

```text
sales_marketing_intelligence/
├── app.py
├── database/db.py
├── utils/auth.py
├── utils/data.py
├── utils/metrics.py
├── requirements.txt
├── README.md
├── .gitignore
├── .streamlit/config.toml
└── sample_data/
```
