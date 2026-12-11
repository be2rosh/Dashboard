# RevenueOS — Sales CRM Dashboard

RevenueOS is an internal sales CRM reporting workspace built around sales opportunities, customer accounts, salesperson performance, daily sales activities and targets. It is not a lead-generation or campaign-marketing dashboard.

## Sales CRM modules

- **Sales Overview:** closed-won revenue, open pipeline value, open opportunities, won/lost deals, win rate and salesperson performance.
- **Opportunity Pipeline:** CRM stages, opportunity values and searchable opportunity records.
- **Customer Accounts:** customer opportunity history, closed-won revenue and open pipeline by account.
- **Sales Performance:** results by salesperson, employee code, designation, division and territory.
- **Sales Activities:** daily calls, meetings, follow-ups, proposals and task reporting.
- **Sales Targets:** target achievement for revenue, deals, opportunities and sales activity measures.
- **Purchase Orders:** separate PO register with CSV/XLSX upload, validation, vendor/invoice/payment tracking, filters and exports.
- **Reports:** filtered Excel and CSV exports.
- **Data Management:** import sales opportunities and targets from CSV/XLSX templates.

## Sales CRM fields and filters

Sales records use the original core fields: `date`, `deal_id`, `owner`, `region`, `product`, `channel`, `customer`, `status` and `revenue`.

The CRM also supports optional dimensions used by the report filters:

- `division`, `zone`, `state`, `city`
- `employee_designation`, `employee_name`, `employee_code`
- `client_type`, `sub_type`

These columns are optional in sales imports. When populated, they appear as dropdown filters across relevant report pages. Existing sales records are retained; the application adds missing optional columns to an existing sales table using a backward-compatible schema update. Existing rows use the sales owner as the employee name when no employee name has been recorded.

## Purchase order register

Use the **Purchase Orders** sidebar page to upload a PO register as CSV/XLSX or the multi-sheet cost/dispatch workbook. The importer recognizes the `Purchase Order`, `CPM` and `Assets PO dispatch Details` sheets. Unrecognized sheets such as summary tabs are ignored. Each imported row is previewed and validated before the user confirms import.

The Purchase Order and CPM sheets are stored as invoice/PO register rows. The Assets PO dispatch Details sheet is stored separately and indexed by both its own `PO No` and its `Logisitc Vendor PO no`. The report lookup accepts either reference. A match is made only on an exact PO number; it does not infer relationships between different PO-number ranges.

PO Number and Vendor Name are required. PO Date can be blank in the source (for example, a cancelled PO); such rows remain searchable by PO Number. Repeated PO numbers are permitted because a PO may have multiple invoice or line-item rows. In the source workbook, the first repeated Due Date heading contains the due-status text (Payment Due / Within Timeline / Not Applicable), and the second contains a days value; these are stored separately as Due Status and Due in Days. The first Payment Status column is used; the second is retained as a detail field. Import appends rows, so re-importing the same file creates duplicates.

Opportunity status is taken directly from the CRM `status` field. Known won statuses are classified as Won; known lost/cancelled statuses are classified as Lost; other CRM stages remain Open. Update the status values in `utils/crm.py` if your CRM uses different closed-stage names.

## Access model

The application has one Admin account; its default username is `be2rosh`. Credentials are stored in private Streamlit Secrets and are never committed to this repository. Passwords are verified with PBKDF2-HMAC-SHA256.

Generate a salt and password hash locally:

```bash
python scripts/generate_auth_config.py
```

Copy the generated `[auth]` block into local `.streamlit/secrets.toml` or the hosting provider's private Secrets settings. Never commit real secrets.

## Environment and local setup

- Python **3.14** is used in CI to match the supplied Community Cloud deployment log.
- Dependencies are constrained in `requirements.txt`.
- Streamlit settings are in `.streamlit/config.toml`.
- The visual system is in `assets/style.css`; login, sidebar and page-header templates are in `assets/*.html`.

### Windows PowerShell

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .streamlit/secrets.toml.example .streamlit/secrets.toml
python scripts/generate_auth_config.py
streamlit run app.py
```

### macOS / Linux

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
python scripts/generate_auth_config.py
streamlit run app.py
```

For a shared deployment, configure a persistent PostgreSQL database using `DATABASE_URL` or private Streamlit Secrets:

```toml
[database]
url = "postgresql://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require"
```

SQLite is intended for local development only. Keep secrets and customer data out of Git.

## Sales opportunity import template

The required columns are `date, deal_id, owner, status, revenue`. Optional CRM columns may be included:

```text
date,deal_id,owner,employee_name,employee_code,employee_designation,division,zone,state,city,region,client_type,sub_type,customer,product,channel,status,revenue
```

Targets use `owner, metric, target, period_start, period_end`. Supported target metrics are Revenue, Deals, Opportunities, Calls, Meetings, Follow-ups, Proposals, Tasks Completed and Tasks Pending.

Sales imports validate required fields, dates, numeric values and duplicate deal IDs. Imports are atomic: if a database conflict occurs, the entire batch is rolled back.

## Quality checks

```bash
pip install -r requirements-dev.txt
ruff check app.py database utils scripts tests --select E4,E7,E9,F
python -m compileall -q app.py database utils scripts tests
pytest -q
```

## Deployment

1. Connect `be2rosh/Dashboard` to Streamlit Community Cloud.
2. Set the Python version to 3.14 in app settings.
3. Add the private `[auth]` and `[database]` configuration.
4. Deploy `app.py` from branch `main`.
5. Use PostgreSQL for persistent hosted sales CRM records.

## Operational notes

- The existing legacy leads and campaign database tables are left untouched for data safety, but they are no longer loaded or shown in the sales CRM interface.
- The dashboard does not currently store contact phone numbers, email addresses, quotations, attachments, reminders or customer interaction history beyond the daily activity log. Those require additional CRM schema fields and workflows.
- Existing schema migration adds only optional sales dimension columns; it does not delete or replace sales records.
- The app does not yet have per-salesperson row-level access; the configured Admin account can view all imported sales records.
