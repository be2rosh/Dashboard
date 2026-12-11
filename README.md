# RevenueOS — Sales & Marketing Intelligence Dashboard

RevenueOS is a Streamlit dashboard for sales, marketing, lead, target, customer revenue and daily execution reporting. It supports CSV/XLSX imports and SQLite for local development or PostgreSQL for shared deployment.

## Access model

The application has one Admin account; its default username is `be2rosh`. Credentials are stored in private Streamlit Secrets and are never committed to this repository. After login, the Admin can access all dashboard sections and import functions. Passwords are verified with PBKDF2-HMAC-SHA256.

Generate a salt and password hash locally. The generator prompts for the password without displaying it:

```bash
python scripts/generate_auth_config.py
```

Copy its `[auth]` output into `.streamlit/secrets.toml` for local use, or into the Streamlit hosting provider's private Secrets settings. Do not commit real secrets.

## Environment

- Python **3.14** for CI, matching the version shown in the supplied Community Cloud deployment log. Community Cloud Python is selected in the app creation Advanced settings, not through `runtime.txt`.
- Dependency constraints are in `requirements.txt`.
- The Streamlit configuration is in `.streamlit/config.toml`.
- The visual theme is maintained in `assets/style.css`; reusable login, sidebar and page-header markup lives in `assets/*.html` and is loaded by `app.py`.
- Analytics and report pages have a shared date-range and page-specific dropdown filter toolbar, with Excel exports of the filtered rows.
- `.gitignore` excludes local secrets, virtual environments, and SQLite database files.

### Windows (PowerShell)

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .streamlit/secrets.toml.example .streamlit/secrets.toml
python scripts/generate_auth_config.py
```

Paste the generated `[auth]` block into `.streamlit/secrets.toml`. For local SQLite, no database section is required.

### macOS / Linux

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
python scripts/generate_auth_config.py
```

Paste the generated `[auth]` block into `.streamlit/secrets.toml`.

## Database configuration

SQLite is used automatically for local development when no database URL is configured. For a shared deployment, use a managed PostgreSQL database and set either:

- Environment variable `DATABASE_URL`, or
- Private Streamlit Secrets:

```toml
[database]
url = "postgresql://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require"
```

Do not commit database URLs or passwords. The application converts standard PostgreSQL URLs to the psycopg 3 driver.

## Run the app

```bash
streamlit run app.py
```

## Run quality checks

Install test and lint dependencies:

```bash
pip install -r requirements-dev.txt
pytest -q
ruff check app.py database utils scripts tests --select E4,E7,E9,F
```

The tests cover dashboard startup/rendering, authentication hashing, metric edge cases, CSV header normalization, data validation, and transaction rollback on import conflicts.

## Features

- Executive KPI overview and shared date-range, owner, region, product, customer, status, source, campaign and channel filters.
- Filtered Excel exports on each analytics/report page.
- Sales analytics, lead funnel and campaign performance.
- Customer revenue, targets and daily activity reporting.
- CSV exports.
- CSV/XLSX upload with schema validation and preview.
- Sidebar shortcut to the Data Management import page.
- Admin sign-in and sign-out.

## Import templates and validation

Use Data Management to select Sales, Leads, Campaigns or Targets, then upload CSV/XLSX. The downloadable templates show the expected headers.

- Sales: `date, deal_id, owner, region, product, channel, customer, status, revenue`
- Leads: `created_at, lead_id, owner, source, region, status`
- Campaigns: `date, campaign, channel, spend, impressions, clicks, leads, conversions, attributed_revenue`
- Targets: `owner, metric, target, period_start, period_end`

Dates must be valid dates. Numeric values must be finite and non-negative; campaign impressions, clicks, leads and conversions must be whole numbers. Sales deal IDs and lead IDs must be unique, both within an upload and in the database. Imports are atomic: if a database uniqueness conflict occurs, the entire batch is rolled back.

Campaign and target imports append rows; no business-key deduplication is currently configured for those datasets.

## Deployment

1. Connect the GitHub repository to Streamlit Community Cloud or another Streamlit host.
2. Configure a persistent PostgreSQL database.
3. Add the `[auth]` and `[database]` sections to the hosting provider's private Secrets settings.
4. In Streamlit Community Cloud, select Python 3.14 in Advanced settings (the supplied deployment log showed Python 3.14.10), paste the private Secrets, and deploy `app.py`. Community Cloud reads dependencies from `requirements.txt`.
5. Keep Streamlit Secrets, database credentials and real customer data out of Git.

## Operational limitations

- Use PostgreSQL for shared/production deployments. Local SQLite is not suitable for concurrent multi-user hosted workloads or ephemeral hosting disks.
- Database `create_all` creates missing tables but does not migrate existing schemas. Use a migration process before changing existing model columns.
- ROMI is meaningful only with a consistent attribution model and reporting window.
- CAC is simplified as campaign spend divided by acquired customers; finance-grade CAC should use fully loaded acquisition costs.
- The application does not include audit logging, SSO/MFA, row-level authorization, scheduled reports, CRM/ads integrations, or automated forecasting. The Admin account has access to all loaded data.
- Protect the deployed application at the hosting/network layer as an additional security control.

## Project structure

```text
.
├── app.py
├── assets/
│   ├── style.css
│   ├── login_header.html
│   ├── sidebar_brand.html
│   └── page_context.html
├── database/
│   ├── __init__.py
│   └── db.py
├── utils/
│   ├── __init__.py
│   ├── auth.py
│   ├── data.py
│   ├── metrics.py
│   └── reporting.py
├── scripts/
│   └── generate_auth_config.py
├── tests/
│   ├── test_app_smoke.py
│   ├── test_auth.py
│   ├── test_data.py
│   └── test_metrics.py
├── .streamlit/
│   ├── config.toml
│   └── secrets.toml.example
├── requirements.txt
├── requirements-dev.txt
└── .gitignore
```
