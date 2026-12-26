"""
Lightweight LinkedIn-launch protection for POST /api/v1/filings/{id}/ask:
1. 30-minute TTL cache keyed by (filing_id, normalized_question) — starter buttons
   and repeat questions return in <10ms at Rs. 0 LLM cost.
2. Sliding-window per-IP rate limiter (25 uncached asks/hour/IP) reading
   Fly-Client-IP / X-Forwarded-For so proxy deployments identify real visitors.
"""

from __future__ import annotations

import re
import time
from collections import OrderedDict, deque

from fastapi import Request

from app.services.mcp_agent import FilingAskResponse

CACHE_TTL_SECONDS = 30 * 60  # 30 minutes
CACHE_MAX_ENTRIES = 500
RATE_LIMIT_MAX_REQUESTS = 25
RATE_LIMIT_WINDOW_SECONDS = 60 * 60  # 1 hour


def normalize_question(question: str) -> str:
    return re.sub(r"\s+", " ", question.strip().lower())


def get_client_ip(request: Request) -> str:
    fly_ip = request.headers.get("fly-client-ip")
    if fly_ip:
        return fly_ip.strip()
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class AskGuard:
    def __init__(
        self,
        ttl_seconds: int = CACHE_TTL_SECONDS,
        max_entries: int = CACHE_MAX_ENTRIES,
        max_requests: int = RATE_LIMIT_MAX_REQUESTS,
        window_seconds: int = RATE_LIMIT_WINDOW_SECONDS,
    ) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._cache: OrderedDict[tuple[str, str], tuple[float, FilingAskResponse]] = OrderedDict()
        self._hits: dict[str, deque[float]] = {}

    def get_cached(self, filing_id: str, question: str) -> FilingAskResponse | None:
        key = (filing_id, normalize_question(question))
        entry = self._cache.get(key)
        if entry is None:
            return None
        expires_at, response = entry
        if time.monotonic() > expires_at:
            self._cache.pop(key, None)
            return None
        self._cache.move_to_end(key)
        return response

    def set_cached(self, filing_id: str, question: str, response: FilingAskResponse) -> None:
        key = (filing_id, normalize_question(question))
        self._cache[key] = (time.monotonic() + self.ttl_seconds, response)
        self._cache.move_to_end(key)
        while len(self._cache) > self.max_entries:
            self._cache.popitem(last=False)

    def check_rate_limit(self, client_ip: str) -> tuple[bool, int]:
        """
        Check & record one uncached request for `client_ip`.
        Returns (allowed, retry_after_seconds).
        """
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._hits.setdefault(client_ip, deque())
        while bucket and bucket[0] < cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(1, int(bucket[0] + self.window_seconds - now))
            return False, retry_after

        bucket.append(now)
        return True, 0


ask_guard = AskGuard()
