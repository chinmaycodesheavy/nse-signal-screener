from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db.models import IngestionRunRow
from app.db.session import get_session
from app.services.pipeline import run_ingestion_pipeline

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/health")
async def health_check(session: AsyncSession = Depends(get_session)) -> dict:
    last_run = (
        await session.execute(
            select(IngestionRunRow).order_by(IngestionRunRow.started_at.desc()).limit(1)
        )
    ).scalar_one_or_none()

    return {
        "status": "ok",
        "last_run": {
            "id": last_run.id,
            "status": last_run.status,
            "started_at": last_run.started_at.isoformat() if last_run.started_at else None,
            "finished_at": last_run.finished_at.isoformat() if last_run.finished_at else None,
            "fetched_count": last_run.fetched_count,
            "new_signal_count": last_run.new_signal_count,
            "new_noise_count": last_run.new_noise_count,
            "error_summary": last_run.error_summary,
        }
        if last_run
        else None,
    }


@router.post("/ingest/trigger")
async def trigger_ingest(
    limit: int = Query(default=30, ge=1, le=100),
    x_ingest_secret: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
) -> dict:
    settings = get_settings()
    if not x_ingest_secret or x_ingest_secret != settings.ingest_secret:
        raise HTTPException(status_code=401, detail="Invalid or missing X-Ingest-Secret")

    run = await run_ingestion_pipeline(session, limit=limit, enrich_mcp=True)
    return {
        "run_id": run.id,
        "status": run.status,
        "fetched_count": run.fetched_count,
        "new_signal_count": run.new_signal_count,
        "new_noise_count": run.new_noise_count,
        "error_summary": run.error_summary,
    }
