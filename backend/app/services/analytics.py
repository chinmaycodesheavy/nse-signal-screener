from __future__ import annotations

from datetime import date, datetime, timezone
from statistics import mean

from app.schemas.market import (
    EodCandle,
    LiveQuote,
    MarketContextDTO,
    PrecedentEvent,
    PrecedentSummary,
)


def compute_sma(candles: list[EodCandle], window: int) -> float | None:
    """Compute Simple Moving Average over the last `window` trading days."""
    if len(candles) < window or window <= 0:
        return None
    ordered = sorted(candles, key=lambda c: c.trade_date)
    closes = [c.close for c in ordered[-window:]]
    return round(mean(closes), 2)


def compute_volume_multiple(today_volume: int | None, candles: list[EodCandle], window: int = 20) -> float | None:
    """Compute today's volume divided by the trailing N-day average EOD volume."""
    if today_volume is None or today_volume <= 0 or not candles:
        return None
    ordered = sorted(candles, key=lambda c: c.trade_date)
    recent = ordered[-window:]
    vols = [c.volume for c in recent if c.volume > 0]
    if not vols:
        return None
    avg_vol = mean(vols)
    if avg_vol <= 0:
        return None
    return round(today_volume / avg_vol, 2)


def compute_pct_from_52w_high(ltp: float | None, high_52w: float | None) -> float | None:
    """Return percentage distance from 52-week high (e.g., -6.2 means 6.2% below 52W high)."""
    if ltp is None or high_52w is None or high_52w <= 0:
        return None
    return round(((ltp - high_52w) / high_52w) * 100.0, 2)


def compute_post_event_return(
    candles: list[EodCandle],
    event_date: date,
    trading_days_ahead: int,
) -> float | None:
    """
    Compute deterministic close-to-close % return `trading_days_ahead` trading days
    after `event_date` relative to the last trading close on or before `event_date`.
    """
    if not candles or trading_days_ahead <= 0:
        return None
    ordered = sorted(candles, key=lambda c: c.trade_date)

    base_idx: int | None = None
    for idx, c in enumerate(ordered):
        if c.trade_date <= event_date:
            base_idx = idx
        else:
            break

    if base_idx is None:
        return None
    target_idx = base_idx + trading_days_ahead
    if target_idx >= len(ordered):
        return None

    base_close = ordered[base_idx].close
    target_close = ordered[target_idx].close
    if base_close <= 0:
        return None
    return round(((target_close - base_close) / base_close) * 100.0, 2)


def compute_precedent_summary(
    candles: list[EodCandle],
    past_filings: list[tuple[str, date, str]],
) -> PrecedentSummary | None:
    """
    Given past similar filings as [(filing_id, announced_date, headline), ...],
    compute +1D and +5D post-event returns deterministically from cached EOD candles.
    """
    if not past_filings or not candles:
        return None

    events: list[PrecedentEvent] = []
    r1_vals: list[float] = []
    r5_vals: list[float] = []

    for filing_id, ann_date, headline in past_filings[:5]:
        r1 = compute_post_event_return(candles, ann_date, 1)
        r5 = compute_post_event_return(candles, ann_date, 5)
        if r1 is not None:
            r1_vals.append(r1)
        if r5 is not None:
            r5_vals.append(r5)
        events.append(
            PrecedentEvent(
                filing_id=filing_id,
                announced_date=ann_date,
                headline=headline,
                return_1d_pct=r1,
                return_5d_pct=r5,
            )
        )

    return PrecedentSummary(
        count=len(events),
        avg_1d_pct=round(mean(r1_vals), 2) if r1_vals else None,
        avg_5d_pct=round(mean(r5_vals), 2) if r5_vals else None,
        events=events,
    )


def build_market_context(
    quote: LiveQuote | None,
    candles: list[EodCandle],
    past_filings: list[tuple[str, date, str]] | None = None,
) -> MarketContextDTO | None:
    """Assemble full deterministic MarketContextDTO from live quote + EOD history."""
    if quote is None and not candles:
        return None

    ordered = sorted(candles, key=lambda c: c.trade_date)
    ltp = quote.ltp if quote and quote.ltp > 0 else (ordered[-1].close if ordered else None)
    day_change = quote.day_change_pct if quote else None
    today_vol = quote.volume if quote else (ordered[-1].volume if ordered else None)

    high_52w = quote.fifty_two_week_high if quote and quote.fifty_two_week_high else (
        max(c.high for c in ordered[-252:]) if ordered else None
    )
    low_52w = quote.fifty_two_week_low if quote and quote.fifty_two_week_low else (
        min(c.low for c in ordered[-252:]) if ordered else None
    )

    sma_50 = compute_sma(ordered, 50)
    sma_200 = compute_sma(ordered, 200)

    return MarketContextDTO(
        ltp=round(ltp, 2) if ltp is not None else None,
        day_change_pct=round(day_change, 2) if day_change is not None else None,
        volume_multiple_20d=compute_volume_multiple(today_vol, ordered, window=20),
        pct_from_52w_high=compute_pct_from_52w_high(ltp, high_52w),
        fifty_two_week_high=round(high_52w, 2) if high_52w is not None else None,
        fifty_two_week_low=round(low_52w, 2) if low_52w is not None else None,
        above_50_dma=(ltp > sma_50) if (ltp is not None and sma_50 is not None) else None,
        above_200_dma=(ltp > sma_200) if (ltp is not None and sma_200 is not None) else None,
        precedent_summary=compute_precedent_summary(ordered, past_filings or []),
        enriched_at=datetime.now(timezone.utc),
    )
