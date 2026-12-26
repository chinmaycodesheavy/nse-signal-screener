from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.models import Base, EodPriceRow, Filing, FilingExtractionRow, MarketContextRow
from app.db.session import get_session
from app.main import create_app


@pytest.mark.asyncio
async def test_feed_stats_detail_and_auth_endpoints(tmp_path):
    db_file = tmp_path / "test_api.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, expire_on_commit=False)

    # Seed 1 signal filing + 1 noise filing + 2 EOD candles
    async with factory() as session:
        sig = Filing(
            id="sig-1",
            source_filing_id="nse:KEC:1",
            symbol="KEC",
            company_name="KEC International Ltd",
            announced_at=datetime.now(timezone.utc),
            raw_subject="Won Rs. 1,150 crore orders",
            raw_category="Bagging/Receiving of Orders/Contracts",
            pdf_url="https://nsearchives.nseindia.in/corporate/sample.pdf",
            is_signal=True,
            filter_stage="llm_signal",
            event_category="ORDER_WIN",
            impact_level="HIGH",
            status="PROCESSED",
        )
        noise = Filing(
            id="noise-1",
            source_filing_id="nse:OIL:1",
            symbol="OILCOUNTUB",
            company_name="Oil Country Tubular Ltd",
            announced_at=datetime.now(timezone.utc),
            raw_subject="Closure of Trading Window",
            raw_category="Trading Window",
            is_signal=False,
            filter_stage="rule_noise",
            event_category="OTHER",
            impact_level="NOISE",
            noise_reason="Routine SEBI PIT trading window closure/opening",
            status="PROCESSED",
        )
        session.add_all([sig, noise])
        await session.flush()

        session.add(
            FilingExtractionRow(
                filing_id="sig-1",
                headline="Won Rs. 1,150 Cr T&D orders across India & UAE",
                deal_value_cr=1150.0,
                counterparty="PowerGrid",
                timeline="18 months",
                bullish_points=["Order book strengthened by Rs. 1,150 Cr"],
                watchout_points=["Execution spans 18 months"],
                evidence_quote="KEC International has secured new orders of Rs. 1,150 crores.",
                evidence_page=1,
                quote_verified=True,
                pdf_truncated=False,
                model_used="gemini-2.5-flash",
            )
        )
        session.add(
            MarketContextRow(
                filing_id="sig-1",
                ltp=1042.5,
                day_change_pct=3.8,
                volume_multiple_20d=2.4,
                pct_from_52w_high=-6.0,
                fifty_two_week_high=1109.0,
                fifty_two_week_low=650.0,
                above_50_dma=True,
                above_200_dma=True,
            )
        )
        session.add_all(
            [
                EodPriceRow(symbol="KEC", trade_date=date.today(), open=1010, high=1050, low=1005, close=1042.5, volume=240000),
            ]
        )
        await session.commit()

    app = create_app()

    async def override_get_session():
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = override_get_session

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # 1. Feed defaults to signal-only
        r = await client.get("/api/v1/feed")
        assert r.status_code == 200
        body = r.json()
        assert body["total_returned"] == 1
        assert body["items"][0]["symbol"] == "KEC"
        assert body["items"][0]["market_context"]["volume_multiple_20d"] == 2.4

        # 2. Include noise toggle returns both
        r_all = await client.get("/api/v1/feed?include_noise=true")
        assert r_all.status_code == 200
        assert r_all.json()["total_returned"] == 2

        # 3. Watchlist symbols filter
        r_sym = await client.get("/api/v1/feed?symbols=INFY,TCS")
        assert r_sym.status_code == 200
        assert r_sym.json()["total_returned"] == 0

        # 3b. Search bar query filter
        r_search = await client.get("/api/v1/feed?q=UAE")
        assert r_search.status_code == 200
        assert r_search.json()["total_returned"] == 1
        assert r_search.json()["items"][0]["symbol"] == "KEC"

        r_search_miss = await client.get("/api/v1/feed?q=nonexistent_xyz")
        assert r_search_miss.status_code == 200
        assert r_search_miss.json()["total_returned"] == 0

        # 4. Detail endpoint includes price_history
        r_det = await client.get("/api/v1/filings/sig-1")
        assert r_det.status_code == 200
        det = r_det.json()
        assert det["extraction"]["deal_value_cr"] == 1150.0
        assert len(det["price_history"]) == 1

        # 5. Today stats
        r_stats = await client.get("/api/v1/stats/today")
        assert r_stats.status_code == 200
        stats = r_stats.json()
        assert stats["scanned_today"] == 2
        assert stats["signals_today"] == 1
        assert stats["noise_hidden_today"] == 1

        # 6. Health endpoint
        r_health = await client.get("/api/v1/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        # 7. Trigger endpoint rejects missing secret
        r_trig = await client.post("/api/v1/ingest/trigger")
        assert r_trig.status_code == 401

    await engine.dispose()
