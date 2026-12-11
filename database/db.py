"""SQLAlchemy models and database session management."""
import os
from contextlib import contextmanager
from datetime import date as date_type

from sqlalchemy import Date, Float, Integer, String, Text, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class Sales(Base):
    __tablename__ = "sales"

    id: Mapped[int] = mapped_column(primary_key=True)
    deal_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    date: Mapped[date_type] = mapped_column(Date, index=True)
    owner: Mapped[str] = mapped_column(String(120), index=True)
    region: Mapped[str] = mapped_column(String(120), default="")
    product: Mapped[str] = mapped_column(String(160), default="")
    channel: Mapped[str] = mapped_column(String(120), default="")
    customer: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(60), index=True)
    revenue: Mapped[float] = mapped_column(Float, default=0)
    division: Mapped[str] = mapped_column(String(120), default="")
    zone: Mapped[str] = mapped_column(String(120), default="")
    state: Mapped[str] = mapped_column(String(120), default="")
    city: Mapped[str] = mapped_column(String(120), default="")
    employee_designation: Mapped[str] = mapped_column(String(120), default="")
    employee_name: Mapped[str] = mapped_column(String(160), default="")
    employee_code: Mapped[str] = mapped_column(String(80), default="")
    client_type: Mapped[str] = mapped_column(String(120), default="")
    sub_type: Mapped[str] = mapped_column(String(120), default="")


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(primary_key=True)
    lead_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    created_at: Mapped[date_type] = mapped_column(Date, index=True)
    owner: Mapped[str] = mapped_column(String(120), default="", index=True)
    source: Mapped[str] = mapped_column(String(120), default="")
    region: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(60), index=True)


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign: Mapped[str] = mapped_column(String(200), index=True)
    date: Mapped[date_type] = mapped_column(Date, index=True)
    channel: Mapped[str] = mapped_column(String(120), default="")
    spend: Mapped[float] = mapped_column(Float, default=0)
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    leads: Mapped[int] = mapped_column(Integer, default=0)
    conversions: Mapped[int] = mapped_column(Integer, default=0)
    attributed_revenue: Mapped[float] = mapped_column(Float, default=0)


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    report_date: Mapped[date_type] = mapped_column(Date, index=True)
    owner: Mapped[str] = mapped_column(String(120), index=True)
    calls: Mapped[int] = mapped_column(Integer, default=0)
    meetings: Mapped[int] = mapped_column(Integer, default=0)
    followups: Mapped[int] = mapped_column(Integer, default=0)
    proposals: Mapped[int] = mapped_column(Integer, default=0)
    tasks_completed: Mapped[int] = mapped_column(Integer, default=0)
    tasks_pending: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")


class Target(Base):
    __tablename__ = "targets"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(String(120), index=True)
    metric: Mapped[str] = mapped_column(String(80), index=True)
    target: Mapped[float] = mapped_column(Float, default=0)
    period_start: Mapped[date_type] = mapped_column(Date)
    period_end: Mapped[date_type] = mapped_column(Date)


def _engine():
    """Build the DB engine from env/secrets, with SQLite as a local fallback."""
    url = os.getenv("DATABASE_URL")
    if not url:
        try:
            import streamlit as st

            url = st.secrets.get("database", {}).get("url")
        except Exception:
            url = None

    if url:
        url = str(url).strip()
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+psycopg://", 1)
        elif url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+psycopg://", 1)
        return create_engine(url, pool_pre_ping=True, pool_recycle=1800)

    return create_engine(
        "sqlite:///revenueos_local.db",
        connect_args={"check_same_thread": False},
    )


engine = _engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def ensure_sales_crm_columns(bind):
    """Add optional CRM dimensions to an existing sales table without dropping data."""
    crm_columns = (
        "division", "zone", "state", "city", "employee_designation",
        "employee_name", "employee_code", "client_type", "sub_type",
    )
    inspector = inspect(bind)
    if "sales" not in inspector.get_table_names():
        return

    existing = {column["name"] for column in inspector.get_columns("sales")}
    missing = [column for column in crm_columns if column not in existing]
    if not missing:
        return

    with bind.begin() as connection:
        for column in missing:
            connection.execute(
                text(
                    f'ALTER TABLE sales ADD COLUMN "{column}" '
                    "VARCHAR(160) NOT NULL DEFAULT ''"
                )
            )


def init_db():
    """Create missing tables and add backward-compatible CRM dimension columns."""
    Base.metadata.create_all(engine)
    ensure_sales_crm_columns(engine)


@contextmanager
def get_session():
    """Yield a database session and roll back automatically on failure."""
    session = SessionLocal()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
