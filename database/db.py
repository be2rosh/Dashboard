import os
from contextlib import contextmanager
from datetime import date
from sqlalchemy import create_engine, String, Float, Integer, Date, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

class Base(DeclarativeBase): pass

class Sales(Base):
    __tablename__="sales"
    id: Mapped[int]=mapped_column(primary_key=True)
    deal_id: Mapped[str]=mapped_column(String(120), unique=True, index=True)
    date: Mapped[date]=mapped_column(Date,index=True)
    owner: Mapped[str]=mapped_column(String(120),index=True)
    region: Mapped[str]=mapped_column(String(120),default="")
    product: Mapped[str]=mapped_column(String(160),default="")
    channel: Mapped[str]=mapped_column(String(120),default="")
    customer: Mapped[str]=mapped_column(String(200),default="")
    status: Mapped[str]=mapped_column(String(60),index=True)
    revenue: Mapped[float]=mapped_column(Float,default=0)

class Lead(Base):
    __tablename__="leads"
    id: Mapped[int]=mapped_column(primary_key=True)
    lead_id: Mapped[str]=mapped_column(String(120),unique=True,index=True)
    created_at: Mapped[date]=mapped_column(Date,index=True)
    owner: Mapped[str]=mapped_column(String(120),default="",index=True)
    source: Mapped[str]=mapped_column(String(120),default="")
    region: Mapped[str]=mapped_column(String(120),default="")
    status: Mapped[str]=mapped_column(String(60),index=True)

class Campaign(Base):
    __tablename__="campaigns"
    id: Mapped[int]=mapped_column(primary_key=True)
    campaign: Mapped[str]=mapped_column(String(200),index=True)
    date: Mapped[date]=mapped_column(Date,index=True)
    channel: Mapped[str]=mapped_column(String(120),default="")
    spend: Mapped[float]=mapped_column(Float,default=0)
    impressions: Mapped[int]=mapped_column(Integer,default=0)
    clicks: Mapped[int]=mapped_column(Integer,default=0)
    leads: Mapped[int]=mapped_column(Integer,default=0)
    conversions: Mapped[int]=mapped_column(Integer,default=0)
    attributed_revenue: Mapped[float]=mapped_column(Float,default=0)

class Activity(Base):
    __tablename__="activities"
    id: Mapped[int]=mapped_column(primary_key=True)
    report_date: Mapped[date]=mapped_column(Date,index=True)
    owner: Mapped[str]=mapped_column(String(120),index=True)
    calls: Mapped[int]=mapped_column(Integer,default=0)
    meetings: Mapped[int]=mapped_column(Integer,default=0)
    followups: Mapped[int]=mapped_column(Integer,default=0)
    proposals: Mapped[int]=mapped_column(Integer,default=0)
    tasks_completed: Mapped[int]=mapped_column(Integer,default=0)
    tasks_pending: Mapped[int]=mapped_column(Integer,default=0)
    notes: Mapped[str]=mapped_column(Text,default="")

class Target(Base):
    __tablename__="targets"
    id: Mapped[int]=mapped_column(primary_key=True)
    owner: Mapped[str]=mapped_column(String(120),index=True)
    metric: Mapped[str]=mapped_column(String(80),index=True)
    target: Mapped[float]=mapped_column(Float,default=0)
    period_start: Mapped[date]=mapped_column(Date)
    period_end: Mapped[date]=mapped_column(Date)

def _engine():
    url=os.getenv("DATABASE_URL")
    try:
        import streamlit as st
        if not url and "database" in st.secrets:
            url=st.secrets["database"].get("url")
    except Exception:
        pass
    if url:
        if url.startswith("postgres://"): url=url.replace("postgres://","postgresql+psycopg://",1)
        elif url.startswith("postgresql://"): url=url.replace("postgresql://","postgresql+psycopg://",1)
        return create_engine(url,pool_pre_ping=True,pool_recycle=1800)
    return create_engine("sqlite:///revenueos_local.db",connect_args={"check_same_thread":False})

engine=_engine()
SessionLocal=sessionmaker(bind=engine,expire_on_commit=False)

def init_db():
    Base.metadata.create_all(engine)

@contextmanager
def get_session():
    session=SessionLocal()
    try:
        yield session
    finally:
        session.close()
