from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.market import EodCandle, MarketContextDTO

EventCategory = Literal[
    "ORDER_WIN",
    "CAPEX",
    "ACQUISITION",
    "PROMOTER",
    "REGULATORY",
    "EARNINGS",
    "CORPORATE_ACTION",
    "OTHER",
]

ImpactLevel = Literal["HIGH", "MEDIUM", "LOW", "NOISE"]


class RawAnnouncement(BaseModel):
    source_filing_id: str
    symbol: str
    company_name: str
    announced_at: datetime
    raw_subject: str
    raw_category: str = ""
    pdf_url: str | None = None


class NoiseClassification(BaseModel):
    is_signal: bool
    event_category: EventCategory
    impact_level: ImpactLevel
    reason: str = Field(max_length=200)


class FilingExtraction(BaseModel):
    headline: str = Field(max_length=160)
    deal_value_cr: float | None = None
    counterparty: str | None = None
    timeline: str | None = None
    bullish_points: list[str] = Field(min_length=1, max_length=3)
    watchout_points: list[str] = Field(default_factory=list, max_length=2)
    evidence_quote: str = Field(
        description="Exact verbatim sentence copied from the PDF supporting the headline/numbers."
    )
    evidence_page: int | None = None


class SignalCardDTO(BaseModel):
    id: str
    symbol: str
    company_name: str
    announced_at: datetime
    raw_subject: str
    raw_category: str
    pdf_url: str | None = None
    is_signal: bool
    filter_stage: str
    event_category: str
    impact_level: str
    noise_reason: str | None = None
    extraction: FilingExtraction | None = None
    quote_verified: bool = False
    pdf_truncated: bool = False
    market_context: MarketContextDTO | None = None


class FilingDetailDTO(SignalCardDTO):
    price_history: list[EodCandle] = Field(default_factory=list)


class FeedResponseDTO(BaseModel):
    items: list[SignalCardDTO]
    next_cursor: str | None = None
    total_returned: int


class TodayStatsDTO(BaseModel):
    scanned_today: int
    noise_hidden_today: int
    signals_today: int
    last_updated_at: datetime | None = None
