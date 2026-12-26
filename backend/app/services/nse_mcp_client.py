from __future__ import annotations

import json
import logging
from datetime import date, datetime
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.config import get_settings
from app.schemas.market import EodCandle, LiveQuote

logger = logging.getLogger(__name__)


def _extract_text_payload(call_result: Any) -> str:
    parts = [getattr(c, "text", str(c)) for c in (call_result.content or [])]
    return "\n".join(parts).strip()


def _parse_date(val: Any) -> date | None:
    if not val:
        return None
    s = str(val).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _parse_candles_from_payload(payload: Any) -> tuple[list[EodCandle], str | None]:
    """Parse EOD OHLCV candles from nse-bhavcopy get_stock_history response."""
    next_end_date: str | None = None
    rows: list[dict[str, Any]] = []

    if isinstance(payload, dict):
        next_end_date = payload.get("next_end_date") or payload.get("nextEndDate")
        for key in ("history", "records", "data", "candles", "prices", "rows"):
            if isinstance(payload.get(key), list):
                rows = payload[key]
                break
    elif isinstance(payload, list):
        rows = payload

    candles: list[EodCandle] = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        td = _parse_date(r.get("date") or r.get("trade_date") or r.get("tradeDate") or r.get("timestamp"))
        if td is None:
            continue
        try:
            open_p = float(r.get("open") or r.get("openPrice") or r.get("OPEN") or 0)
            high_p = float(r.get("high") or r.get("highPrice") or r.get("HIGH") or 0)
            low_p = float(r.get("low") or r.get("lowPrice") or r.get("LOW") or 0)
            close_p = float(r.get("close") or r.get("closePrice") or r.get("CLOSE") or 0)
            vol = int(float(r.get("volume") or r.get("totalTradedVolume") or r.get("TOTTRDQTY") or 0))
            if close_p > 0:
                candles.append(
                    EodCandle(
                        trade_date=td,
                        open=open_p or close_p,
                        high=high_p or close_p,
                        low=low_p or close_p,
                        close=close_p,
                        volume=vol,
                    )
                )
        except (TypeError, ValueError):
            continue

    candles.sort(key=lambda c: c.trade_date)
    return candles, next_end_date


class NseMcpClient:
    """Async client for NSE's official cm-market and nse-bhavcopy MCP servers."""

    def __init__(self, cmmkt_url: str | None = None, bhavcopy_url: str | None = None) -> None:
        settings = get_settings()
        self.cmmkt_url = cmmkt_url or settings.nse_mcp_cmmkt_url
        self.bhavcopy_url = bhavcopy_url or settings.nse_mcp_bhavcopy_url

    async def get_live_quote(self, symbol: str) -> LiveQuote | None:
        """Fetch live/delayed snapshot for an NSE symbol via cm_get_stock_quote."""
        sym = symbol.strip().upper()
        try:
            async with streamable_http_client(self.cmmkt_url) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream, read_timeout_seconds=25.0) as session:
                    await session.initialize()
                    res = await session.call_tool("cm_get_stock_quote", {"symbol": sym})
                    raw = _extract_text_payload(res)
                    data = json.loads(raw)
                    stock = data.get("stock") if isinstance(data, dict) else None
                    if not isinstance(stock, dict):
                        return None
                    return LiveQuote(
                        symbol=sym,
                        ltp=float(stock.get("lastTradedPrice") or 0),
                        day_change_pct=float(stock.get("perChange") or 0),
                        volume=int(float(stock.get("volume") or 0)),
                        fifty_two_week_high=(
                            float(stock["fiftyTwoWeekHigh"]) if stock.get("fiftyTwoWeekHigh") else None
                        ),
                        fifty_two_week_low=(
                            float(stock["fiftyTwoWeekLow"]) if stock.get("fiftyTwoWeekLow") else None
                        ),
                        latest_timestamp=stock.get("latestTimestamp"),
                    )
        except Exception as exc:
            logger.warning("cm_get_stock_quote failed for %s: %s", sym, exc)
            return None

    async def get_eod_history(self, symbol: str, chunks: int = 4) -> list[EodCandle]:
        """
        Fetch up to ~12 months of EOD OHLCV candles from nse-bhavcopy by chaining
        3-month `get_stock_history` calls using `next_end_date`.
        """
        sym = symbol.strip().upper()
        all_by_date: dict[date, EodCandle] = {}
        end_date = "today"

        try:
            async with streamable_http_client(self.bhavcopy_url) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream, read_timeout_seconds=30.0) as session:
                    await session.initialize()
                    for _ in range(max(1, chunks)):
                        res = await session.call_tool(
                            "get_stock_history",
                            {"symbol": sym, "months": 3, "endDate": end_date},
                        )
                        raw = _extract_text_payload(res)
                        try:
                            payload = json.loads(raw)
                        except json.JSONDecodeError:
                            logger.warning("Non-JSON get_stock_history response for %s: %s", sym, raw[:200])
                            break

                        candles, next_end = _parse_candles_from_payload(payload)
                        for c in candles:
                            all_by_date[c.trade_date] = c

                        if not next_end or next_end == end_date:
                            break
                        end_date = next_end
        except Exception as exc:
            logger.warning("get_stock_history failed for %s: %s", sym, exc)

        return sorted(all_by_date.values(), key=lambda c: c.trade_date)
