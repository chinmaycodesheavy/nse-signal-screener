"""
Arize Phoenix (OpenTelemetry / OpenInference) Observability Setup.

Supports both:
- Phoenix Cloud (`PHOENIX_COLLECTOR_ENDPOINT` + `PHOENIX_API_KEY`)
- Local Phoenix (`PHOENIX_ENABLED=true` -> defaults to `http://localhost:6006/v1/traces`)

Automatically instruments all `google-genai` calls and exposes a tracer for
custom `AGENT` and `TOOL` (NSE MCP) spans. Safe no-op when disabled.
"""

from __future__ import annotations

import logging
import os

from opentelemetry import trace

from app.config import get_settings

logger = logging.getLogger(__name__)

_initialized = False


def init_observability() -> bool:
    """Initialize Arize Phoenix OTEL tracing once per process. Returns True if active."""
    global _initialized
    if _initialized:
        return True

    settings = get_settings()
    endpoint = (settings.phoenix_collector_endpoint or "").strip()
    api_key = (settings.phoenix_api_key or "").strip()

    if not settings.phoenix_enabled and not endpoint:
        return False

    try:
        from phoenix.otel import register

        headers: dict[str, str] | None = None
        if api_key:
            # Phoenix Cloud uses Bearer auth / api_key header via PHOENIX_API_KEY
            os.environ.setdefault("PHOENIX_API_KEY", api_key)
            headers = {"api_key": api_key, "authorization": f"Bearer {api_key}"}

        kwargs: dict = {
            "project_name": settings.phoenix_project_name,
            "auto_instrument": True,
            "batch": True,
        }
        if endpoint:
            kwargs["endpoint"] = endpoint
        if headers:
            kwargs["headers"] = headers

        register(**kwargs)
        _initialized = True
        logger.info(
            "Arize Phoenix tracing enabled (project=%s, endpoint=%s)",
            settings.phoenix_project_name,
            endpoint or "default(localhost:6006)",
        )
        return True
    except Exception as exc:
        logger.warning("Failed to initialize Arize Phoenix tracing (%s); continuing without tracing", exc)
        return False


def get_tracer(name: str = "nse_signal_screener") -> trace.Tracer:
    return trace.get_tracer(name)
