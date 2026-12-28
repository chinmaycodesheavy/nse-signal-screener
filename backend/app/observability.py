"""
Arize AX & Arize Phoenix (OpenTelemetry / OpenInference) Observability Setup.

Supports:
1. Arize AX (`ARIZE_SPACE_ID` + `ARIZE_API_KEY`) -> app.arize.com
2. Arize Phoenix Cloud (`PHOENIX_COLLECTOR_ENDPOINT` + `PHOENIX_API_KEY`) -> app.phoenix.arize.com
3. Local Arize Phoenix (`PHOENIX_ENABLED=true`) -> http://localhost:6006/v1/traces

Automatically instruments all `google-genai` calls and exposes a tracer for
custom `AGENT`, `TOOL` (NSE MCP), and `CHAIN` spans. Safe no-op when unconfigured.
"""

from __future__ import annotations

import logging
import os

from opentelemetry import trace

from app.config import get_settings

logger = logging.getLogger(__name__)

_initialized = False


def init_observability() -> bool:
    """Initialize Arize AX or Arize Phoenix OTEL tracing once per process."""
    global _initialized
    if _initialized:
        return True

    settings = get_settings()
    arize_space_id = (settings.arize_space_id or "").strip()
    arize_api_key = (settings.arize_api_key or "").strip()

    # Path 1: Arize AX (app.arize.com)
    if arize_space_id and arize_api_key:
        try:
            from arize.otel import register as arize_register
            from openinference.instrumentation.google_genai import GoogleGenAIInstrumentor

            tracer_provider = arize_register(
                space_id=arize_space_id,
                api_key=arize_api_key,
                project_name=settings.phoenix_project_name,
                batch=True,
            )
            GoogleGenAIInstrumentor().instrument(tracer_provider=tracer_provider)
            _initialized = True
            logger.info(
                "Arize AX tracing enabled (project=%s, space=%s)",
                settings.phoenix_project_name,
                arize_space_id[:12] + "...",
            )
            return True
        except Exception as exc:
            logger.warning("Failed to initialize Arize AX tracing (%s); continuing without tracing", exc)
            return False

    # Path 2: Arize Phoenix (Phoenix Cloud or local localhost:6006)
    endpoint = (settings.phoenix_collector_endpoint or "").strip()
    phoenix_key = (settings.phoenix_api_key or "").strip()
    if not settings.phoenix_enabled and not endpoint:
        return False

    try:
        from phoenix.otel import register as phoenix_register

        headers: dict[str, str] | None = None
        if phoenix_key:
            os.environ.setdefault("PHOENIX_API_KEY", phoenix_key)
            headers = {"api_key": phoenix_key, "authorization": f"Bearer {phoenix_key}"}

        kwargs: dict = {
            "project_name": settings.phoenix_project_name,
            "auto_instrument": True,
            "batch": True,
        }
        if endpoint:
            kwargs["endpoint"] = endpoint
        if headers:
            kwargs["headers"] = headers

        phoenix_register(**kwargs)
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
