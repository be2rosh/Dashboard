from datetime import date

import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from database.db import Base, Lead, Sales
from utils.data import import_records, normalize_columns, validate_frame


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_generic_id_alias_maps_by_dataset():
    sales = normalize_columns(pd.DataFrame({"id": ["0007"], "sale_date": ["2026-12-01"], "owner": ["a"], "status": ["Won"], "amount": ["10"]}), "Sales")
    leads = normalize_columns(pd.DataFrame({"id": ["L-07"], "lead_date": ["2026-12-01"], "status": ["New"]}), "Leads")
    assert "deal_id" in sales.columns
    assert "lead_id" in leads.columns
    assert sales.iloc[0]["deal_id"] == "0007"


def test_sales_import_maps_employee_name_to_required_owner():
    frame = normalize_columns(
        pd.DataFrame({
            "date": ["2026-12-01"],
            "deal_id": ["CRM-EMP-1"],
            "employee_name": ["Asha Sharma"],
            "status": ["Negotiation"],
            "revenue": ["1000"],
        }),
        "Sales",
    )
    assert frame.iloc[0]["owner"] == "Asha Sharma"
    assert frame.iloc[0]["employee_name"] == "Asha Sharma"


def test_normalize_rejects_duplicate_canonical_columns():
    frame = pd.DataFrame({"deal_id": ["A"], "sale_id": ["B"]})
    with pytest.raises(ValueError, match="same field"):
        normalize_columns(frame, "Sales")


def test_validate_sales_rejects_blank_required_and_duplicate_ids():
    frame = pd.DataFrame({
        "date": ["2026-12-01", "2026-12-02"],
        "deal_id": ["A", "A"],
        "owner": ["  ", "seller"],
        "status": ["Won", "Won"],
        "revenue": ["10", "20"],
    })
    _, errors = validate_frame("Sales", frame)
    assert any("owner contains blank" in error for error in errors)
    assert any("Duplicate deal_id" in error for error in errors)


def test_campaign_counts_must_be_whole_numbers():
    frame = pd.DataFrame({
        "date": ["2026-12-01"], "campaign": ["Launch"], "channel": ["Search"],
        "spend": ["10"], "impressions": ["10.5"], "clicks": ["2"],
        "leads": ["1"], "conversions": ["1"], "attributed_revenue": ["20"],
    })
    _, errors = validate_frame("Campaigns", frame)
    assert any("impressions must contain whole numbers" in error for error in errors)


def test_empty_upload_is_rejected():
    _, errors = validate_frame("Sales", pd.DataFrame(columns=["date", "deal_id", "owner", "status", "revenue"]))
    assert errors == ["The uploaded file contains no data rows."]


def test_import_inserts_leads_using_lead_id(db_session):
    frame = pd.DataFrame({
        "created_at": [date(2026, 12, 1)], "lead_id": ["LEAD-1"],
        "status": ["New"], "owner": ["rep1"], "source": ["Website"], "region": ["West"],
    })
    assert import_records(db_session, "Leads", frame) == 1
    saved = db_session.scalar(select(Lead).where(Lead.lead_id == "LEAD-1"))
    assert saved is not None


def test_sales_import_persists_sales_crm_dimensions(db_session):
    frame = pd.DataFrame([{
        "date": date(2026, 12, 1),
        "deal_id": "CRM-100",
        "owner": "rep01",
        "employee_name": "Asha Sharma",
        "employee_code": "EMP-01",
        "employee_designation": "Senior Sales Manager",
        "division": "North",
        "zone": "Zone A",
        "state": "Delhi",
        "city": "New Delhi",
        "region": "NCR",
        "client_type": "Corporate",
        "sub_type": "Enterprise",
        "customer": "Acme Ltd",
        "product": "Service Plan",
        "channel": "Direct",
        "status": "Negotiation",
        "revenue": 250000,
    }])
    assert import_records(db_session, "Sales", frame) == 1
    saved = db_session.scalar(select(Sales).where(Sales.deal_id == "CRM-100"))
    assert saved.employee_name == "Asha Sharma"
    assert saved.employee_code == "EMP-01"
    assert saved.division == "North"
    assert saved.zone == "Zone A"
    assert saved.state == "Delhi"
    assert saved.city == "New Delhi"
    assert saved.client_type == "Corporate"
    assert saved.sub_type == "Enterprise"


def test_import_conflict_rolls_back_entire_batch(db_session):
    db_session.add(Sales(deal_id="EXISTING", date=date(2026, 12, 1), owner="rep", status="Won", revenue=100))
    db_session.commit()
    frame = pd.DataFrame([
        {"date": date(2026, 12, 2), "deal_id": "NEW", "owner": "rep", "status": "Won", "revenue": 200},
        {"date": date(2026, 12, 3), "deal_id": "EXISTING", "owner": "rep", "status": "Won", "revenue": 300},
    ])
    with pytest.raises(ValueError, match="entire upload was rolled back"):
        import_records(db_session, "Sales", frame)
    assert db_session.scalar(select(Sales).where(Sales.deal_id == "NEW")) is None
