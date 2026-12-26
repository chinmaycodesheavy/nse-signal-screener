from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Filing(Base):
    __tablename__ = "filings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_filing_id: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    symbol: Mapped[str] = mapped_column(String(32), index=True)
    company_name: Mapped[str] = mapped_column(String(255))
    announced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    raw_subject: Mapped[str] = mapped_column(Text)
    raw_category: Mapped[str] = mapped_column(String(128), default="")
    pdf_url: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_signal: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    filter_stage: Mapped[str] = mapped_column(String(32), default="rule_noise")
    event_category: Mapped[str] = mapped_column(String(32), default="OTHER", index=True)
    impact_level: Mapped[str] = mapped_column(String(16), default="NOISE")
    noise_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    extraction: Mapped[FilingExtractionRow | None] = relationship(
        back_populates="filing", uselist=False, cascade="all, delete-orphan"
    )
    market_context: Mapped[MarketContextRow | None] = relationship(
        back_populates="filing", uselist=False, cascade="all, delete-orphan"
    )


class FilingExtractionRow(Base):
    __tablename__ = "filing_extractions"

    filing_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("filings.id", ondelete="CASCADE"), primary_key=True
    )
    headline: Mapped[str] = mapped_column(String(200))
    deal_value_cr: Mapped[float | None] = mapped_column(Float, nullable=True)
    counterparty: Mapped[str | None] = mapped_column(String(255), nullable=True)
    timeline: Mapped[str | None] = mapped_column(String(128), nullable=True)
    bullish_points: Mapped[list[str]] = mapped_column(JSON, default=list)
    watchout_points: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence_quote: Mapped[str] = mapped_column(Text)
    evidence_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quote_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    pdf_truncated: Mapped[bool] = mapped_column(Boolean, default=False)
    model_used: Mapped[str] = mapped_column(String(64), default="heuristic")

    filing: Mapped[Filing] = relationship(back_populates="extraction")


class MarketContextRow(Base):
    __tablename__ = "market_contexts"

    filing_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("filings.id", ondelete="CASCADE"), primary_key=True
    )
    ltp: Mapped[float | None] = mapped_column(Float, nullable=True)
    day_change_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume_multiple_20d: Mapped[float | None] = mapped_column(Float, nullable=True)
    pct_from_52w_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    fifty_two_week_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    fifty_two_week_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    above_50_dma: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    above_200_dma: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    precedent_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    enriched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    filing: Mapped[Filing] = relationship(back_populates="market_context")


class EodPriceRow(Base):
    __tablename__ = "eod_prices"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[float] = mapped_column(Float)
    high: Mapped[float] = mapped_column(Float)
    low: Mapped[float] = mapped_column(Float)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[int] = mapped_column(BigInteger)


class IngestionRunRow(Base):
    __tablename__ = "ingestion_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fetched_count: Mapped[int] = mapped_column(Integer, default=0)
    new_signal_count: Mapped[int] = mapped_column(Integer, default=0)
    new_noise_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="RUNNING")
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
