from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    EodPriceRow,
    Filing,
    FilingExtractionRow,
    IngestionRunRow,
    MarketContextRow,
)
from app.schemas.market import EodCandle
from app.services.analytics import build_market_context
from app.services.announcements import fetch_nse_announcements
from app.services.extractor import extract_filing_details
from app.services.noise_filter import classify_announcement
from app.services.nse_mcp_client import NseMcpClient
from app.services.pdf_parser import download_and_parse_pdf

logger = logging.getLogger(__name__)


async def _get_or_fetch_eod_candles(
    session: AsyncSession,
    mcp_client: NseMcpClient,
    symbol: str,
) -> list[EodCandle]:
    """Read cached EOD prices from DB; fetch from nse-bhavcopy only if cache is stale or missing."""
    stmt = (
        select(EodPriceRow)
        .where(EodPriceRow.symbol == symbol)
        .order_by(EodPriceRow.trade_date.asc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    freshness_cutoff = date.today() - timedelta(days=4)

    if len(rows) >= 50 and rows[-1].trade_date >= freshness_cutoff:
        return [
            EodCandle(
                trade_date=r.trade_date,
                open=r.open,
                high=r.high,
                low=r.low,
                close=r.close,
                volume=r.volume,
            )
            for r in rows
        ]

    # Fetch 4 chunks (~1 year) when cold, or 1 chunk (~3 months) when refreshing
    chunks = 4 if len(rows) < 50 else 1
    fetched = await mcp_client.get_eod_history(symbol, chunks=chunks)
    if fetched:
        for c in fetched:
            existing = await session.get(EodPriceRow, (symbol, c.trade_date))
            if existing is None:
                session.add(
                    EodPriceRow(
                        symbol=symbol,
                        trade_date=c.trade_date,
                        open=c.open,
                        high=c.high,
                        low=c.low,
                        close=c.close,
                        volume=c.volume,
                    )
                )
        await session.flush()

    # Merge cached + newly fetched
    merged: dict[date, EodCandle] = {
        r.trade_date: EodCandle(
            trade_date=r.trade_date,
            open=r.open,
            high=r.high,
            low=r.low,
            close=r.close,
            volume=r.volume,
        )
        for r in rows
    }
    for c in fetched:
        merged[c.trade_date] = c
    return sorted(merged.values(), key=lambda c: c.trade_date)


async def _get_past_similar_filings(
    session: AsyncSession,
    symbol: str,
    event_category: str,
    exclude_filing_id: str,
) -> list[tuple[str, date, str]]:
    stmt = (
        select(Filing, FilingExtractionRow)
        .outerjoin(FilingExtractionRow, Filing.id == FilingExtractionRow.filing_id)
        .where(
            Filing.symbol == symbol,
            Filing.event_category == event_category,
            Filing.is_signal.is_(True),
            Filing.id != exclude_filing_id,
        )
        .order_by(Filing.announced_at.desc())
        .limit(5)
    )
    results = (await session.execute(stmt)).all()
    out: list[tuple[str, date, str]] = []
    for filing, extraction in results:
        headline = extraction.headline if extraction else filing.raw_subject[:100]
        out.append((filing.id, filing.announced_at.date(), headline))
    return out


async def run_ingestion_pipeline(
    session: AsyncSession,
    limit: int = 30,
    enrich_mcp: bool = True,
) -> IngestionRunRow:
    """
    Execute one full analyze-once ingestion run:
    0) Fetch NSE announcements & deduplicate
    1) Stage 1 two-tier noise filter
    2) Stage 2 bounded PDF download + grounded extraction (signals only)
    3) Stage 3 NSE MCP live quote + cached EOD history + deterministic analytics
    """
    run = IngestionRunRow(status="RUNNING")
    session.add(run)
    await session.flush()

    errors: list[str] = []
    mcp_client = NseMcpClient()

    try:
        announcements = await fetch_nse_announcements(limit=limit)
        run.fetched_count = len(announcements)

        for ann in announcements:
            # Deduplicate by source_filing_id
            existing = (
                await session.execute(
                    select(Filing.id).where(Filing.source_filing_id == ann.source_filing_id)
                )
            ).scalar_one_or_none()
            if existing is not None:
                continue

            # Stage 1: Noise Filter
            classification, filter_stage = classify_announcement(ann)

            filing = Filing(
                source_filing_id=ann.source_filing_id,
                symbol=ann.symbol,
                company_name=ann.company_name,
                announced_at=ann.announced_at,
                raw_subject=ann.raw_subject,
                raw_category=ann.raw_category,
                pdf_url=ann.pdf_url,
                is_signal=classification.is_signal,
                filter_stage=filter_stage,
                event_category=classification.event_category,
                impact_level=classification.impact_level,
                noise_reason=None if classification.is_signal else classification.reason,
                status="PROCESSED" if not classification.is_signal else "PENDING",
            )
            session.add(filing)
            await session.flush()

            if not classification.is_signal:
                run.new_noise_count += 1
                continue

            # Stage 2: Bounded PDF Parse + Grounded Extraction
            parsed_pdf = None
            if ann.pdf_url:
                try:
                    parsed_pdf = await download_and_parse_pdf(ann.pdf_url)
                except Exception as exc:
                    logger.warning("PDF parse failed for %s: %s", ann.symbol, exc)
                    errors.append(f"PDF({ann.symbol}): {exc}")

            extraction, quote_verified, model_used = extract_filing_details(ann, parsed_pdf)
            session.add(
                FilingExtractionRow(
                    filing_id=filing.id,
                    headline=extraction.headline,
                    deal_value_cr=extraction.deal_value_cr,
                    counterparty=extraction.counterparty,
                    timeline=extraction.timeline,
                    bullish_points=extraction.bullish_points,
                    watchout_points=extraction.watchout_points,
                    evidence_quote=extraction.evidence_quote,
                    evidence_page=extraction.evidence_page,
                    quote_verified=quote_verified,
                    pdf_truncated=parsed_pdf.pdf_truncated if parsed_pdf else False,
                    model_used=model_used,
                )
            )

            # Stage 3: NSE MCP Enrichment + Deterministic Math (graceful degradation)
            if enrich_mcp:
                try:
                    quote = await mcp_client.get_live_quote(ann.symbol)
                    candles = await _get_or_fetch_eod_candles(session, mcp_client, ann.symbol)
                    past = await _get_past_similar_filings(
                        session, ann.symbol, classification.event_category, filing.id
                    )
                    ctx = build_market_context(quote, candles, past)
                    if ctx is not None:
                        session.add(
                            MarketContextRow(
                                filing_id=filing.id,
                                ltp=ctx.ltp,
                                day_change_pct=ctx.day_change_pct,
                                volume_multiple_20d=ctx.volume_multiple_20d,
                                pct_from_52w_high=ctx.pct_from_52w_high,
                                fifty_two_week_high=ctx.fifty_two_week_high,
                                fifty_two_week_low=ctx.fifty_two_week_low,
                                above_50_dma=ctx.above_50_dma,
                                above_200_dma=ctx.above_200_dma,
                                precedent_summary=(
                                    ctx.precedent_summary.model_dump(mode="json")
                                    if ctx.precedent_summary
                                    else None
                                ),
                            )
                        )
                except Exception as exc:
                    logger.warning("MCP enrichment failed for %s: %s", ann.symbol, exc)
                    errors.append(f"MCP({ann.symbol}): {exc}")

            filing.status = "PROCESSED"
            run.new_signal_count += 1

        run.status = "PARTIAL" if errors else "SUCCESS"
        run.error_summary = "; ".join(errors[:5]) if errors else None
    except Exception as exc:
        logger.exception("Ingestion pipeline failed")
        run.status = "FAILED"
        run.error_summary = f"{type(exc).__name__}: {exc}"
    finally:
        run.finished_at = datetime.now(timezone.utc)
        await session.commit()

    return run
