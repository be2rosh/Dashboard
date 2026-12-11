"""Backward-compatible CRM dimension migration tests."""
from sqlalchemy import create_engine, inspect, text

from database.db import ensure_sales_crm_columns


def test_ensure_sales_crm_columns_adds_missing_fields_idempotently():
    engine = create_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE sales (id INTEGER PRIMARY KEY, deal_id VARCHAR(120))"
            ))

        ensure_sales_crm_columns(engine)
        ensure_sales_crm_columns(engine)

        columns = {column["name"] for column in inspect(engine).get_columns("sales")}
        assert {
            "division", "zone", "state", "city", "employee_designation",
            "employee_name", "employee_code", "client_type", "sub_type",
        }.issubset(columns)
    finally:
        engine.dispose()
