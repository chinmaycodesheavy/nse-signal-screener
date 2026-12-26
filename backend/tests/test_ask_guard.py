from __future__ import annotations

from app.services.ask_guard import AskGuard
from app.services.mcp_agent import FilingAskResponse


def test_ask_guard_cache_normalizes_whitespace_and_case():
    guard = AskGuard(ttl_seconds=60, max_entries=10)
    resp = FilingAskResponse(answer="Test answer", tools_called=[], model_used="gemini-3.5-flash")
    guard.set_cached("filing-1", "Compare  6M   vs Nifty 50", resp)

    hit = guard.get_cached("filing-1", "  compare 6m vs nifty 50 ")
    assert hit is not None
    assert hit.answer == "Test answer"
    assert guard.get_cached("filing-2", "compare 6m vs nifty 50") is None


def test_ask_guard_rate_limiter_enforces_cap():
    guard = AskGuard(max_requests=2, window_seconds=3600)
    assert guard.check_rate_limit("1.2.3.4")[0] is True
    assert guard.check_rate_limit("1.2.3.4")[0] is True
    allowed, retry_after = guard.check_rate_limit("1.2.3.4")
    assert allowed is False
    assert retry_after >= 1
    # Different IP is unaffected
    assert guard.check_rate_limit("5.6.7.8")[0] is True
