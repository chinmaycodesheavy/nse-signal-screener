from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class EodCandle(BaseModel):
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: int


class LiveQuote(BaseModel):
    symbol: str
    ltp: float
    day_change_pct: float
    volume: int
    fifty_two_week_high: float | None = None
    fifty_two_week_low: float | None = None
    latest_timestamp: str | None = None


class PrecedentEvent(BaseModel):
    filing_id: str
    announced_date: date
    headline: str
    return_1d_pct: float | None = None
    return_5d_pct: float | None = None


class PrecedentSummary(BaseModel):
    count: int = 0
    avg_1d_pct: float | None = None
    avg_5d_pct: float | None = None
    events: list[PrecedentEvent] = Field(default_factory=list)


class MarketContextDTO(BaseModel):
    ltp: float | None = None
    day_change_pct: float | None = None
    volume_multiple_20d: float | None = None
    pct_from_52w_high: float | None = None
    fifty_two_week_high: float | None = None
    fifty_two_week_low: float | None = None
    above_50_dma: bool | None = None
    above_200_dma: bool | None = None
    precedent_summary: PrecedentSummary | None = None
    enriched_at: datetime | None = None
