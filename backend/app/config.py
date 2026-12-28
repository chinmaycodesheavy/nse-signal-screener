from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_SQLITE_URL = f"sqlite+aiosqlite:///{(BACKEND_DIR / 'dev.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = DEFAULT_SQLITE_URL
    gemini_api_key: str | None = None
    llm_api_key: str | None = None
    classifier_model: str = "gemini-3.5-flash-lite"
    extractor_model: str = "gemini-3.5-flash"

    nse_mcp_cmmkt_url: str = "https://mcp.nseindia.in/cmmkt/mcp"
    nse_mcp_bhavcopy_url: str = "https://mcp.nseindia.in/bhavcopy/cm/mcp"

    ingest_secret: str = "change-me-in-production"
    cors_origins: str = "http://localhost:3000"

    # Arize AX / Arize Phoenix OpenTelemetry observability (optional)
    arize_space_id: str | None = None
    arize_api_key: str | None = None
    phoenix_enabled: bool = False
    phoenix_collector_endpoint: str | None = None
    phoenix_api_key: str | None = None
    phoenix_project_name: str = "nse-signal-screener"

    max_pdf_pages: int = 10
    max_pdf_bytes: int = 10 * 1024 * 1024
    pdf_timeout_seconds: float = 15.0

    @property
    def active_gemini_key(self) -> str | None:
        key = self.gemini_api_key or self.llm_api_key
        if not key or key == "your_api_key_here":
            return None
        return key

    @property
    def effective_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return "postgresql+asyncpg://" + url[len("postgres://") :]
        if url.startswith("postgresql://"):
            return "postgresql+asyncpg://" + url[len("postgresql://") :]
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
