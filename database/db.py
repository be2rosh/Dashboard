"""SQLAlchemy models and database session management."""
import os
from contextlib import contextmanager

from sqlalchemy import Date, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class Sales(Base):
    __tablename__ = "sales"

    id: Mapped[int] = mapped_column(primary_key=True)
    deal_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    date: Mapped[__import__("datetime").date] = mapped_column(Date, index=True)
    owner: Mapped[str] = mapped_column(String(120), index=True)
    region: Mapped[str] = mapped_column(String(120), default="")
    product: Mapped[str] = mapped_column(String(160), default="")
    channel: Mapped[str] = mapped_column(String(120), default="")
    customer: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(60), index=True)
    revenue: Mapped[float] = mapped_column(Float, default=0)


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(primary_key=True)
    lead_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    created_at: Mapped[__import__("datetime").date] = mapped_column(Date, index=True)
    owner: Mapped[str] = mapped_column(String(120), default="", index=True)
    source: Mapped[str] = mapped_column(String(120), default="")
    region: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(60), index=True)


class Campaign(Base):
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    campaign: Mapped[str] = mapped_column(String(200), index=True)
    date: Mapped[__import__("datetime").date] = mapped_column(Date, index=True)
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
    report_date: Mapped[__import__("datetime").date] = mapped_column(Date, index=True)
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
    period_start: Mapped[__import__("datetime").date] = mapped_column(Date)
    period_end: Mapped[__import__("datetime").date] = mapped_column(Date)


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


def init_db():
    """Create missing tables. Existing schema changes require migrations."""
    Base.metadata.create_all(engine)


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
