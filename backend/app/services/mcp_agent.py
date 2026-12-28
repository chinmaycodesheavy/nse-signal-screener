"""
Fast Agentic NSE MCP Deep-Dive Service.
Uses `gemini-3.5-flash-lite` + cached MCP tool schemas + parallel tool execution
so interactive drawer queries respond in ~3-5 seconds instead of 20-30s.
"""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import AsyncExitStack
from typing import Any

from google import genai
from google.genai import types
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field

from app.config import get_settings
from app.observability import get_tracer

logger = logging.getLogger(__name__)
tracer = get_tracer("nse_mcp_agent")

# Curated analytical subset from NSE's 43 official MCP tools
CMMKT_AGENT_TOOLS = {
    "cm_get_stock_quote",
    "cm_get_index_quote",
}

BHAVCOPY_AGENT_TOOLS = {
    "get_stock_vs_index",
    "get_corporate_actions",
    "get_price_performance",
    "get_volume_analysis",
    "get_volatility",
    "moving_average",
    "get_52_week_high_low",
    "get_market_mood",
}

AGENT_SYSTEM_PROMPT = """You are a strictly scoped Indian equity research assistant embedded inside the NSE Filing Signal Screener.
You have live access to official National Stock Exchange (NSE) MCP tools (`cm-market` and `nse-bhavcopy`).

STRICT SCOPE & GUARDRAILS (MUST OBEY):
1. TOPIC GUARDRAIL: You may ONLY answer questions about:
   - The specific NSE corporate filing provided in context,
   - The company / NSE ticker provided in context (price, returns, volume, volatility, moving averages, 52W range, corporate actions), or
   - Related Indian stock market / NSE indices and market mood (e.g. Nifty 50, India VIX, sector benchmarks).
   If the user asks ANYTHING off-topic (general knowledge, geography like capitals, coding, politics, sports, personal chat, jokes, recipes, etc.), DO NOT call any MCP tools and DO NOT answer the off-topic question. Reply ONLY with:
   "I can only answer questions about this NSE filing, {symbol}, and Indian stock market data via NSE MCP. Try asking about 6M performance vs Nifty 50, corporate actions, volatility, or volume trends."
2. SEBI NON-ADVISORY GUARDRAIL: Never provide buy/sell/hold recommendations, price targets, or personalized investment advice. If asked whether to buy or sell, politely refuse investment advice and offer objective NSE market data instead.
3. TOOL GROUNDING: For valid in-scope market questions, ALWAYS call the relevant NSE MCP tool(s) before citing numbers. Call all needed tools in a SINGLE parallel batch when possible. When checking 52-week ranges or multi-month returns, also call `get_corporate_actions` to check for splits/bonuses.
4. Keep answers crisp, structured with Markdown headings & bullets, and quote exact dates and numbers returned by NSE MCP."""


class ToolCallTrace(BaseModel):
    tool_name: str
    server: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result_preview: str = ""


class FilingAskResponse(BaseModel):
    answer: str
    tools_called: list[ToolCallTrace] = Field(default_factory=list)
    model_used: str


# Process-wide cache of MCP tool schemas (avoids list_tools() round-trips on every /ask)
_cached_declarations: list[types.FunctionDeclaration] | None = None
_cached_tool_server: dict[str, str] = {}


def _sanitize_schema_for_gemini(schema: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(schema, dict):
        return {"type": "object", "properties": {}}
    out: dict[str, Any] = {}
    for k, v in schema.items():
        if k in ("additionalProperties", "$schema", "title"):
            continue
        if k == "properties" and isinstance(v, dict):
            out[k] = {pk: _sanitize_schema_for_gemini(pv) for pk, pv in v.items()}
        elif k == "items" and isinstance(v, dict):
            out[k] = _sanitize_schema_for_gemini(v)
        else:
            out[k] = v
    return out


def _extract_mcp_text(call_result: Any) -> str:
    parts = [getattr(c, "text", str(c)) for c in (call_result.content or [])]
    return "\n".join(parts).strip()


async def _fetch_server_declarations(
    server_label: str,
    url: str,
    allowlist: set[str],
) -> tuple[list[types.FunctionDeclaration], dict[str, str]]:
    decls: list[types.FunctionDeclaration] = []
    mapping: dict[str, str] = {}
    async with streamable_http_client(url) as (r, w):
        async with ClientSession(r, w, read_timeout_seconds=20.0) as session:
            await session.initialize()
            listed = await session.list_tools()
            for t in listed.tools:
                if t.name not in allowlist:
                    continue
                mapping[t.name] = server_label
                desc = (t.description or "").strip().splitlines()[0][:240]
                decls.append(
                    types.FunctionDeclaration(
                        name=t.name,
                        description=desc,
                        parameters_json_schema=_sanitize_schema_for_gemini(t.input_schema),
                    )
                )
    return decls, mapping


async def _get_tool_declarations() -> tuple[list[types.FunctionDeclaration], dict[str, str]]:
    global _cached_declarations, _cached_tool_server
    if _cached_declarations is not None and _cached_tool_server:
        return _cached_declarations, _cached_tool_server

    settings = get_settings()
    (cm_decls, cm_map), (bh_decls, bh_map) = await asyncio.gather(
        _fetch_server_declarations("cm-market", settings.nse_mcp_cmmkt_url, CMMKT_AGENT_TOOLS),
        _fetch_server_declarations("nse-bhavcopy", settings.nse_mcp_bhavcopy_url, BHAVCOPY_AGENT_TOOLS),
    )
    _cached_declarations = cm_decls + bh_decls
    _cached_tool_server = {**cm_map, **bh_map}
    return _cached_declarations, _cached_tool_server


async def _execute_mcp_batch(
    calls: list[tuple[str, str, dict[str, Any]]],
) -> list[tuple[str, str, dict[str, Any], str]]:
    """Execute all requested MCP tool calls in parallel, opening only needed server(s)."""
    settings = get_settings()
    needed_servers = {srv for _, srv, _ in calls if srv in ("cm-market", "nse-bhavcopy")}

    async with AsyncExitStack() as stack:
        sessions: dict[str, ClientSession] = {}

        async def _open_server(label: str, url: str) -> None:
            r, w = await stack.enter_async_context(streamable_http_client(url))
            sess = await stack.enter_async_context(ClientSession(r, w, read_timeout_seconds=25.0))
            await sess.initialize()
            sessions[label] = sess

        if "cm-market" in needed_servers:
            await _open_server("cm-market", settings.nse_mcp_cmmkt_url)
        if "nse-bhavcopy" in needed_servers:
            await _open_server("nse-bhavcopy", settings.nse_mcp_bhavcopy_url)

        async def _run_one(t_name: str, srv: str, t_args: dict[str, Any]) -> tuple[str, str, dict[str, Any], str]:
            with tracer.start_as_current_span(f"mcp_tool:{srv}:{t_name}") as span:
                span.set_attribute("openinference.span.kind", "TOOL")
                span.set_attribute("tool.name", t_name)
                span.set_attribute("nse.mcp.server", srv)
                span.set_attribute("input.value", json.dumps(t_args, default=str))
                sess = sessions.get(srv)
                if sess is None:
                    err = f"Error: unknown tool '{t_name}'"
                    span.set_attribute("output.value", err)
                    return t_name, srv, t_args, err
                try:
                    res = await sess.call_tool(t_name, t_args)
                    text = _extract_mcp_text(res)
                    span.set_attribute("output.value", text[:2000])
                    return t_name, srv, t_args, text
                except Exception as exc:
                    err = f"Tool error: {exc}"
                    span.set_attribute("output.value", err)
                    return t_name, srv, t_args, err

        return list(await asyncio.gather(*(_run_one(n, s, a) for n, s, a in calls)))


async def run_filing_mcp_agent(
    *,
    symbol: str,
    company_name: str,
    event_category: str,
    headline: str,
    evidence_quote: str | None,
    question: str,
    max_rounds: int = 3,
) -> FilingAskResponse:
    """Run a fast, bounded Gemini + NSE MCP multi-tool agent loop."""
    with tracer.start_as_current_span("nse_mcp_filing_agent") as root_span:
        root_span.set_attribute("openinference.span.kind", "AGENT")
        root_span.set_attribute("nse.symbol", symbol)
        root_span.set_attribute("nse.event_category", event_category)
        root_span.set_attribute("input.value", question)

        settings = get_settings()
        api_key = settings.active_gemini_key
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured in backend/.env")

        client = genai.Client(api_key=api_key)
        declarations, tool_server_map = await _get_tool_declarations()
        gemini_tools = [types.Tool(function_declarations=declarations)]

        context_prompt = (
            f"Filing Context:\n"
            f"- NSE Symbol: {symbol}\n"
            f"- Company: {company_name}\n"
            f"- Event Category: {event_category}\n"
            f"- Headline: {headline}\n"
            f"- Verbatim PDF Quote: {evidence_quote or 'N/A'}\n\n"
            f"User Question: {question}"
        )

        contents: list[types.Content] = [
            types.Content(role="user", parts=[types.Part.from_text(text=context_prompt)])
        ]

        # Use fast flash-lite first for snappy interactive drawer UX; fall back to flash if needed
        model_name = settings.classifier_model
        fallback_model = settings.extractor_model
        system_prompt = AGENT_SYSTEM_PROMPT.format(symbol=symbol)
        traces: list[ToolCallTrace] = []
        final_text = ""

        for _ in range(max_rounds):
            try:
                resp = await asyncio.to_thread(
                    client.models.generate_content,
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        tools=gemini_tools,
                        temperature=0.1,
                    ),
                )
            except Exception as exc:
                if model_name != fallback_model:
                    logger.warning("Agent model %s failed (%s); falling back to %s", model_name, exc, fallback_model)
                    model_name = fallback_model
                    resp = await asyncio.to_thread(
                        client.models.generate_content,
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=system_prompt,
                            tools=gemini_tools,
                            temperature=0.1,
                        ),
                    )
                else:
                    raise

            candidate = resp.candidates[0] if resp.candidates else None
            if candidate and candidate.content:
                contents.append(candidate.content)

            fn_calls = resp.function_calls or []
            if not fn_calls:
                final_text = (resp.text or "").strip()
                break

            batch = [
                (fc.name or "", tool_server_map.get(fc.name or "", "unknown"), dict(fc.args or {}))
                for fc in fn_calls
            ]
            results = await _execute_mcp_batch(batch)

            response_parts: list[types.Part] = []
            for t_name, srv, t_args, tool_output in results:
                traces.append(
                    ToolCallTrace(
                        tool_name=t_name,
                        server=srv,
                        arguments=t_args,
                        result_preview=tool_output[:260],
                    )
                )
                response_parts.append(
                    types.Part.from_function_response(
                        name=t_name,
                        response={"result": tool_output[:6000]},
                    )
                )

            contents.append(types.Content(role="user", parts=response_parts))

        if not final_text:
            final_text = "Completed NSE MCP tool lookups, but could not synthesize a final summary. Please try rephrasing your question."

        root_span.set_attribute("output.value", final_text[:4000])
        root_span.set_attribute("nse.model_used", model_name)
        root_span.set_attribute("nse.tools_called_count", len(traces))

        return FilingAskResponse(
            answer=final_text,
            tools_called=traces,
            model_used=model_name,
        )
