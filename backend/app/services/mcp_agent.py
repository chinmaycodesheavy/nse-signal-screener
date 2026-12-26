"""
Agentic NSE MCP Deep-Dive Service.
Gives Gemini 3.5 Flash live access to curated analytical tools from NSE's official
`cm-market` and `nse-bhavcopy` MCP servers so the model dynamically chooses and
chains tools to answer user questions about a specific corporate filing.
"""

from __future__ import annotations

import logging
from contextlib import AsyncExitStack
from typing import Any

from google import genai
from google.genai import types
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, Field

from app.config import get_settings

logger = logging.getLogger(__name__)

# Curated analytical subset from NSE's 43 official MCP tools (keeps prompt clean & fast)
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

AGENT_SYSTEM_PROMPT = """You are an analytical Indian equity research assistant embedded inside the NSE Filing Signal Screener.
You have live access to official National Stock Exchange (NSE) MCP tools (`cm-market` and `nse-bhavcopy`).

Rules:
1. ALWAYS call the relevant NSE MCP tool(s) before citing prices, index comparisons, corporate actions, volatility, or market mood. Never guess or fabricate numbers.
2. When checking 52-week ranges or multi-month returns, call `get_corporate_actions` if there is any chance a split or bonus distorts unadjusted prices.
3. Be concise, structured (short bullets), and specific. Quote exact dates and numbers returned by NSE MCP.
4. STRICT SEBI GUARDRAIL: Never provide buy/sell/hold recommendations, price targets, or investment advice. Keep analysis purely factual and educational."""


class ToolCallTrace(BaseModel):
    tool_name: str
    server: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    result_preview: str = ""


class FilingAskResponse(BaseModel):
    answer: str
    tools_called: list[ToolCallTrace] = Field(default_factory=list)
    model_used: str


def _sanitize_schema_for_gemini(schema: dict[str, Any] | None) -> dict[str, Any]:
    """Strip JSON Schema keys Gemini's FunctionDeclaration rejects (e.g. additionalProperties)."""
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


async def run_filing_mcp_agent(
    *,
    symbol: str,
    company_name: str,
    event_category: str,
    headline: str,
    evidence_quote: str | None,
    question: str,
    max_rounds: int = 4,
) -> FilingAskResponse:
    """Run a bounded Gemini + NSE MCP multi-tool agent loop for one filing question."""
    settings = get_settings()
    api_key = settings.active_gemini_key
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured in backend/.env")

    client = genai.Client(api_key=api_key)
    traces: list[ToolCallTrace] = []

    async with AsyncExitStack() as stack:
        # Open both official NSE MCP sessions for this agent turn
        cm_r, cm_w = await stack.enter_async_context(
            streamable_http_client(settings.nse_mcp_cmmkt_url)
        )
        cm_session = await stack.enter_async_context(
            ClientSession(cm_r, cm_w, read_timeout_seconds=25.0)
        )
        await cm_session.initialize()

        bh_r, bh_w = await stack.enter_async_context(
            streamable_http_client(settings.nse_mcp_bhavcopy_url)
        )
        bh_session = await stack.enter_async_context(
            ClientSession(bh_r, bh_w, read_timeout_seconds=30.0)
        )
        await bh_session.initialize()

        # Discover live tool definitions directly from both NSE MCP servers
        tool_router: dict[str, tuple[str, ClientSession]] = {}
        declarations: list[types.FunctionDeclaration] = []

        for server_label, session, allowlist in (
            ("cm-market", cm_session, CMMKT_AGENT_TOOLS),
            ("nse-bhavcopy", bh_session, BHAVCOPY_AGENT_TOOLS),
        ):
            listed = await session.list_tools()
            for t in listed.tools:
                if t.name not in allowlist:
                    continue
                tool_router[t.name] = (server_label, session)
                desc = (t.description or "").strip().splitlines()[0][:240]
                declarations.append(
                    types.FunctionDeclaration(
                        name=t.name,
                        description=desc,
                        parameters_json_schema=_sanitize_schema_for_gemini(t.input_schema),
                    )
                )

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

        model_name = settings.extractor_model
        final_text = ""

        for _ in range(max_rounds):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=AGENT_SYSTEM_PROMPT,
                        tools=gemini_tools,
                        temperature=0.1,
                    ),
                )
            except Exception as exc:
                # Fallback to flash-lite if primary flash hits transient 503
                if model_name != settings.classifier_model:
                    logger.warning("Primary agent model %s failed (%s); retrying with %s", model_name, exc, settings.classifier_model)
                    model_name = settings.classifier_model
                    resp = client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=AGENT_SYSTEM_PROMPT,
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

            # Execute every requested NSE MCP tool call and feed results back to Gemini
            response_parts: list[types.Part] = []
            for fc in fn_calls:
                t_name = fc.name or ""
                t_args = dict(fc.args or {})
                routed = tool_router.get(t_name)
                if routed is None:
                    tool_output = f"Error: unknown tool '{t_name}'"
                    server_label = "unknown"
                else:
                    server_label, target_session = routed
                    try:
                        mcp_res = await target_session.call_tool(t_name, t_args)
                        tool_output = _extract_mcp_text(mcp_res)
                    except Exception as exc:
                        tool_output = f"Tool error: {exc}"

                traces.append(
                    ToolCallTrace(
                        tool_name=t_name,
                        server=server_label,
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

        return FilingAskResponse(
            answer=final_text,
            tools_called=traces,
            model_used=model_name,
        )
