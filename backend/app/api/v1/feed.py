from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import EodPriceRow, Filing, FilingExtractionRow, IngestionRunRow
from app.db.session import get_session
from app.schemas.filing import (
    FeedResponseDTO,
    FilingDetailDTO,
    FilingExtraction,
    SignalCardDTO,
    TodayStatsDTO,
)
from app.schemas.market import EodCandle, MarketContextDTO, PrecedentSummary
from app.services.announcements import NSE_HEADERS
from app.services.ask_guard import ask_guard, get_client_ip
from app.services.mcp_agent import FilingAskResponse, run_filing_mcp_agent

router = APIRouter(prefix="/api/v1", tags=["feed"])


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _filing_to_dto(f: Filing) -> SignalCardDTO:
    extraction_dto = None
    quote_verified = False
    pdf_truncated = False
    if f.extraction is not None:
        extraction_dto = FilingExtraction(
            headline=f.extraction.headline,
            deal_value_cr=f.extraction.deal_value_cr,
            counterparty=f.extraction.counterparty,
            timeline=f.extraction.timeline,
            bullish_points=f.extraction.bullish_points or ["Official NSE corporate disclosure"],
            watchout_points=f.extraction.watchout_points or [],
            evidence_quote=f.extraction.evidence_quote,
            evidence_page=f.extraction.evidence_page,
        )
        quote_verified = bool(f.extraction.quote_verified)
        pdf_truncated = bool(f.extraction.pdf_truncated)

    market_dto = None
    if f.market_context is not None:
        mc = f.market_context
        precedent = (
            PrecedentSummary.model_validate(mc.precedent_summary)
            if mc.precedent_summary
            else None
        )
        market_dto = MarketContextDTO(
            ltp=mc.ltp,
            day_change_pct=mc.day_change_pct,
            volume_multiple_20d=mc.volume_multiple_20d,
            pct_from_52w_high=mc.pct_from_52w_high,
            fifty_two_week_high=mc.fifty_two_week_high,
            fifty_two_week_low=mc.fifty_two_week_low,
            above_50_dma=mc.above_50_dma,
            above_200_dma=mc.above_200_dma,
            precedent_summary=precedent,
            enriched_at=_as_utc(mc.enriched_at),
        )

    return SignalCardDTO(
        id=f.id,
        symbol=f.symbol,
        company_name=f.company_name,
        announced_at=_as_utc(f.announced_at) or f.announced_at,
        raw_subject=f.raw_subject,
        raw_category=f.raw_category,
        pdf_url=f.pdf_url,
        is_signal=f.is_signal,
        filter_stage=f.filter_stage,
        event_category=f.event_category,
        impact_level=f.impact_level,
        noise_reason=f.noise_reason,
        extraction=extraction_dto,
        quote_verified=quote_verified,
        pdf_truncated=pdf_truncated,
        market_context=market_dto,
    )


@router.get("/feed", response_model=FeedResponseDTO)
async def get_feed(
    response: Response,
    q: str | None = Query(default=None, description="Search symbol, company, subject, or headline"),
    category: str | None = Query(default=None, description="Filter by EventCategory"),
    impact: str | None = Query(default=None, description="Filter by HIGH/MEDIUM/LOW"),
    symbols: str | None = Query(default=None, description="Comma-separated watchlist tickers"),
    include_noise: bool = Query(default=False, description="Include filtered noise filings"),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),
) -> FeedResponseDTO:
    response.headers["Cache-Control"] = "public, max-age=60"

    stmt = (
        select(Filing)
        .outerjoin(FilingExtractionRow, Filing.id == FilingExtractionRow.filing_id)
        .options(selectinload(Filing.extraction), selectinload(Filing.market_context))
        .order_by(Filing.announced_at.desc(), Filing.created_at.desc())
    )

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Filing.symbol.ilike(pattern),
                Filing.company_name.ilike(pattern),
                Filing.raw_subject.ilike(pattern),
                FilingExtractionRow.headline.ilike(pattern),
            )
        )

    if not include_noise:
        stmt = stmt.where(Filing.is_signal.is_(True))

    if category and category.upper() != "ALL":
        stmt = stmt.where(Filing.event_category == category.upper())

    if impact and impact.upper() != "ALL":
        stmt = stmt.where(Filing.impact_level == impact.upper())

    if symbols:
        sym_list = [s.strip().upper() for s in symbols.split(",") if s.strip()]
        if sym_list:
            stmt = stmt.where(Filing.symbol.in_(sym_list))

    stmt = stmt.offset(offset).limit(limit + 1)
    rows = list((await session.execute(stmt)).scalars().all())

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    items = [_filing_to_dto(f) for f in page_rows]
    next_cursor = str(offset + limit) if has_more else None

    return FeedResponseDTO(
        items=items,
        next_cursor=next_cursor,
        total_returned=len(items),
    )


@router.get("/filings/{filing_id}", response_model=FilingDetailDTO)
async def get_filing_detail(
    filing_id: str,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> FilingDetailDTO:
    response.headers["Cache-Control"] = "public, max-age=60"

    stmt = (
        select(Filing)
        .options(selectinload(Filing.extraction), selectinload(Filing.market_context))
        .where(Filing.id == filing_id)
    )
    filing = (await session.execute(stmt)).scalar_one_or_none()
    if filing is None:
        raise HTTPException(status_code=404, detail="Filing not found")

    # Fetch last ~95 calendar days (~3 months) of cached EOD candles for the chart
    cutoff = (datetime.now(timezone.utc) - timedelta(days=95)).date()
    price_stmt = (
        select(EodPriceRow)
        .where(EodPriceRow.symbol == filing.symbol, EodPriceRow.trade_date >= cutoff)
        .order_by(EodPriceRow.trade_date.asc())
    )
    price_rows = (await session.execute(price_stmt)).scalars().all()
    candles = [
        EodCandle(
            trade_date=p.trade_date,
            open=p.open,
            high=p.high,
            low=p.low,
            close=p.close,
            volume=p.volume,
        )
        for p in price_rows
    ]

    base_dto = _filing_to_dto(filing)
    return FilingDetailDTO(**base_dto.model_dump(), price_history=candles)


@router.get("/filings/{filing_id}/pdf")
async def proxy_filing_pdf(
    filing_id: str,
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Stream official NSE PDF inline with NSE browser headers to avoid blank hotlink pages."""
    filing = (
        await session.execute(select(Filing).where(Filing.id == filing_id))
    ).scalar_one_or_none()
    if filing is None or not filing.pdf_url:
        raise HTTPException(status_code=404, detail="PDF not found for this filing")

    try:
        async with httpx.AsyncClient(
            headers=NSE_HEADERS, follow_redirects=True, timeout=20.0
        ) as client:
            upstream = await client.get(filing.pdf_url)
            upstream.raise_for_status()
            return Response(
                content=upstream.content,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": f'inline; filename="{filing.symbol}_filing.pdf"',
                    "Cache-Control": "public, max-age=3600",
                },
            )
    except Exception:
        # Fallback to direct official URL if upstream CDN blocks cloud IP
        return RedirectResponse(url=filing.pdf_url, status_code=302)


@router.get("/stats/today", response_model=TodayStatsDTO)
async def get_today_stats(
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> TodayStatsDTO:
    response.headers["Cache-Control"] = "public, max-age=60"

    # Use rolling 24h window so the stat bar stays informative around midnight/weekends
    since = datetime.now(timezone.utc) - timedelta(hours=24)

    total = (
        await session.execute(select(func.count(Filing.id)).where(Filing.announced_at >= since))
    ).scalar_one() or 0
    signals = (
        await session.execute(
            select(func.count(Filing.id)).where(
                Filing.announced_at >= since, Filing.is_signal.is_(True)
            )
        )
    ).scalar_one() or 0

    # If 24h window is empty (e.g. weekend/holiday), fall back to all-time counts so UI isn't blank
    if total == 0:
        total = (await session.execute(select(func.count(Filing.id)))).scalar_one() or 0
        signals = (
            await session.execute(select(func.count(Filing.id)).where(Filing.is_signal.is_(True)))
        ).scalar_one() or 0

    last_run = (
        await session.execute(
            select(IngestionRunRow)
            .where(IngestionRunRow.finished_at.is_not(None))
            .order_by(IngestionRunRow.finished_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    return TodayStatsDTO(
        scanned_today=int(total),
        noise_hidden_today=int(total - signals),
        signals_today=int(signals),
        last_updated_at=_as_utc(last_run.finished_at) if last_run else None,
    )


class FilingAskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=400)


@router.post("/filings/{filing_id}/ask", response_model=FilingAskResponse)
async def ask_about_filing(
    filing_id: str,
    body: FilingAskRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> FilingAskResponse:
    """Run an agentic Gemini + Official NSE MCP deep-dive on a specific filing."""
    # 1. Fast path: return 30-min cached answer without consuming rate limit or LLM quota
    cached = ask_guard.get_cached(filing_id, body.question)
    if cached is not None:
        response.headers["X-Ask-Cache"] = "HIT"
        return cached

    # 2. Enforce generous per-IP rate limit on uncached live agent calls
    client_ip = get_client_ip(request)
    allowed, retry_after = ask_guard.check_rate_limit(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit reached (25 live AI queries/hour). Try again in {retry_after}s.",
            headers={"Retry-After": str(retry_after)},
        )

    stmt = (
        select(Filing)
        .options(selectinload(Filing.extraction))
        .where(Filing.id == filing_id)
    )
    filing = (await session.execute(stmt)).scalar_one_or_none()
    if filing is None:
        raise HTTPException(status_code=404, detail="Filing not found")

    headline = filing.extraction.headline if filing.extraction else filing.raw_subject
    quote = filing.extraction.evidence_quote if filing.extraction else None

    try:
        result = await run_filing_mcp_agent(
            symbol=filing.symbol,
            company_name=filing.company_name,
            event_category=filing.event_category,
            headline=headline,
            evidence_quote=quote,
            question=body.question,
        )
        ask_guard.set_cached(filing_id, body.question, result)
        response.headers["X-Ask-Cache"] = "MISS"
        return result
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MCP agent error: {exc}") from exc
