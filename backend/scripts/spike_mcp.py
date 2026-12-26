"""
Phase 0 Spike: Connect to NSE's official remote MCP servers, inspect all exposed tools
and input schemas, and test a sample query on each endpoint.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

ENDPOINTS = {
    "cm-market (live snapshot)": "https://mcp.nseindia.in/cmmkt/mcp",
    "nse-bhavcopy (5Y EOD history)": "https://mcp.nseindia.in/bhavcopy/cm/mcp",
}


async def inspect_endpoint(label: str, url: str) -> dict[str, Any]:
    print("=" * 72)
    print(f"Connecting to {label}: {url}")
    print("=" * 72)
    summary: dict[str, Any] = {"label": label, "url": url, "tools": [], "sample_call": None}

    async with streamable_http_client(url) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream, read_timeout_seconds=30.0) as session:
            init_result = await session.initialize()
            server_info = getattr(init_result, "serverInfo", None)
            print(f"Connected! Server info: {server_info}")

            tools_result = await session.list_tools()
            tools = tools_result.tools
            print(f"Found {len(tools)} tools:\n")

            for idx, tool in enumerate(tools, start=1):
                schema = tool.input_schema or {}
                props = list((schema.get("properties") or {}).keys())
                req = schema.get("required") or []
                print(f"  {idx:2d}. {tool.name}")
                if tool.description:
                    first_line = tool.description.strip().splitlines()[0]
                    print(f"      Desc: {first_line[:110]}")
                print(f"      Args: {props} (required: {req})")
                summary["tools"].append(
                    {
                        "name": tool.name,
                        "description": tool.description,
                        "inputSchema": schema,
                    }
                )

            # Try a lightweight read-only sample call if we find a stock/quote/history tool
            candidate = None
            for tool in tools:
                name_l = tool.name.lower()
                props = (tool.input_schema or {}).get("properties") or {}
                if any(k in props for k in ("symbol", "ticker", "stock_symbol")) and any(
                    word in name_l for word in ("quote", "price", "ltp", "stock", "history", "summary")
                ):
                    candidate = tool
                    break

            if candidate:
                props = (candidate.input_schema or {}).get("properties") or {}
                sym_key = next(k for k in ("symbol", "ticker", "stock_symbol") if k in props)
                args = {sym_key: "RELIANCE"}
                print(f"\nRunning sample call: {candidate.name}({args})")
                try:
                    result = await session.call_tool(candidate.name, args)
                    text_parts = [
                        getattr(c, "text", str(c))
                        for c in (result.content or [])
                    ]
                    preview = "\n".join(text_parts)[:600]
                    print(f"Sample response preview:\n{preview}\n")
                    summary["sample_call"] = {"tool": candidate.name, "args": args, "preview": preview}
                except Exception as exc:
                    print(f"Sample call failed (may need extra required args): {exc}\n")

    return summary


async def main() -> None:
    results = []
    for label, url in ENDPOINTS.items():
        try:
            res = await inspect_endpoint(label, url)
            results.append(res)
        except Exception as exc:
            print(f"\n[ERROR] Failed to connect to {label} ({url}): {type(exc).__name__}: {exc}\n")
            results.append({"label": label, "url": url, "error": f"{type(exc).__name__}: {exc}"})

    out_path = Path(__file__).resolve().parent / "mcp_schemas_snapshot.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"Saved full schema snapshot to {out_path}")


if __name__ == "__main__":
    asyncio.run(main())
