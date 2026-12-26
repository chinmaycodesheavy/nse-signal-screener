from __future__ import annotations

from datetime import date, timedelta

from app.schemas.market import EodCandle, LiveQuote
from app.services.analytics import (
    build_market_context,
    compute_pct_from_52w_high,
    compute_post_event_return,
    compute_precedent_summary,
    compute_sma,
    compute_volume_multiple,
)


def _make_candles(n: int = 210, base_close: float = 100.0, base_vol: int = 1000) -> list[EodCandle]:
    start = date(2026, 1, 1)
    candles: list[EodCandle] = []
    for i in range(n):
        close = base_close + i * 0.5
        candles.append(
            EodCandle(
                trade_date=start + timedelta(days=i),
                open=close - 0.5,
                high=close + 1.0,
                low=close - 1.0,
                close=close,
                volume=base_vol,
            )
        )
    return candles


def test_compute_sma_exact_and_insufficient_history():
    candles = _make_candles(60, base_close=100.0)
    assert compute_sma(candles, 50) is not None
    assert compute_sma(candles, 200) is None

    small = [
        EodCandle(trade_date=date(2026, 1, d), open=10, high=11, low=9, close=float(d * 10), volume=100)
        for d in range(1, 6)
    ]
    assert compute_sma(small, 5) == 30.0


def test_compute_volume_multiple():
    candles = _make_candles(30, base_vol=1000)
    assert compute_volume_multiple(2500, candles, window=20) == 2.5
    assert compute_volume_multiple(0, candles, window=20) is None
    assert compute_volume_multiple(None, candles, window=20) is None


def test_compute_pct_from_52w_high():
    assert compute_pct_from_52w_high(94.0, 100.0) == -6.0
    assert compute_pct_from_52w_high(100.0, 100.0) == 0.0
    assert compute_pct_from_52w_high(100.0, 0.0) is None


def test_post_event_return_and_precedent_summary():
    candles = [
        EodCandle(trade_date=date(2026, 1, 1), open=100, high=101, low=99, close=100.0, volume=1000),
        EodCandle(trade_date=date(2026, 1, 2), open=100, high=106, low=100, close=105.0, volume=2000),
        EodCandle(trade_date=date(2026, 1, 5), open=105, high=107, low=104, close=106.0, volume=1500),
        EodCandle(trade_date=date(2026, 1, 6), open=106, high=108, low=105, close=107.0, volume=1200),
        EodCandle(trade_date=date(2026, 1, 7), open=107, high=109, low=106, close=108.0, volume=1100),
        EodCandle(trade_date=date(2026, 1, 8), open=108, high=111, low=107, close=110.0, volume=1300),
    ]
    # Announcement on Jan 1 -> +1D is Jan 2 (+5%), +5D is Jan 8 (+10%)
    assert compute_post_event_return(candles, date(2026, 1, 1), 1) == 5.0
    assert compute_post_event_return(candles, date(2026, 1, 1), 5) == 10.0
    # Announcement on weekend Jan 3 -> uses Jan 2 base (105.0); +1D is Jan 5 (106.0 -> +0.95%)
    assert compute_post_event_return(candles, date(2026, 1, 3), 1) == 0.95

    summary = compute_precedent_summary(candles, [("f1", date(2026, 1, 1), "Won ₹500 Cr order")])
    assert summary is not None
    assert summary.count == 1
    assert summary.avg_1d_pct == 5.0
    assert summary.avg_5d_pct == 10.0


def test_build_market_context_full():
    candles = _make_candles(210, base_close=100.0, base_vol=1000)
    quote = LiveQuote(
        symbol="KEC",
        ltp=250.0,
        day_change_pct=3.8,
        volume=2400,
        fifty_two_week_high=265.96,
        fifty_two_week_low=99.0,
    )
    ctx = build_market_context(quote, candles)
    assert ctx is not None
    assert ctx.ltp == 250.0
    assert ctx.volume_multiple_20d == 2.4
    assert ctx.above_50_dma is True
    assert ctx.above_200_dma is True
    assert ctx.pct_from_52w_high == -6.0
