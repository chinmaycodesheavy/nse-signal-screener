"""CLI entrypoint to run one ingestion pass (used locally and by GitHub Actions cron)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# Allow running directly as `python scripts/run_ingest.py`
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import get_session_factory, init_db
from app.observability import init_observability
from app.services.pipeline import run_ingestion_pipeline

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


async def _main(limit: int, no_mcp: bool) -> None:
    init_observability()
    await init_db()
    factory = get_session_factory()
    async with factory() as session:
        run = await run_ingestion_pipeline(session, limit=limit, enrich_mcp=not no_mcp)
        print(
            f"\nIngestion complete: status={run.status} | fetched={run.fetched_count} | "
            f"new_signals={run.new_signal_count} | new_noise={run.new_noise_count}"
        )
        if run.error_summary:
            print(f"Warnings: {run.error_summary}")
        if run.status == "FAILED":
            sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run NSE Signal Screener ingestion pipeline")
    parser.add_argument("--limit", type=int, default=20, help="Max announcements to fetch")
    parser.add_argument("--no-mcp", action="store_true", help="Skip NSE MCP enrichment")
    args = parser.parse_args()
    asyncio.run(_main(limit=args.limit, no_mcp=args.no_mcp))
