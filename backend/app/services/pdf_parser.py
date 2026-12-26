from __future__ import annotations

import re
from dataclasses import dataclass, field
from io import BytesIO

import httpx
from pypdf import PdfReader

from app.config import get_settings
from app.services.announcements import NSE_HEADERS

# High-signal financial / SEBI Reg 30 keywords for ranking pages in long filings
SIGNAL_KEYWORD_WEIGHTS: list[tuple[re.Pattern[str], float]] = [
    (re.compile(r"\bannexure\b", re.I), 4.0),
    (re.compile(r"\b(crore|crores|cr\.|lakh|lakhs|million|billion)\b", re.I), 3.0),
    (re.compile(r"(₹|rs\.?|inr)\s*[\d,]+", re.I), 3.5),
    (re.compile(r"\b(order\s+value|contract\s+value|consideration|deal\s+size|project\s+cost)\b", re.I), 4.5),
    (re.compile(r"\b(penalty|fine|adjudication|usfda|form\s*483|litigation|show\s+cause)\b", re.I), 4.0),
    (re.compile(r"\b(consolidated|revenue|ebitda|net\s+profit|pat\b|margin|guidance)\b", re.I), 3.0),
    (re.compile(r"\b(capex|capacity\s+expansion|acquisition|merger|demerger|valuation|buyback)\b", re.I), 3.5),
    (re.compile(r"\b(resignation|cessation|promoter|pledge|shareholding)\b", re.I), 2.5),
]

MAX_SCAN_PAGES = 120


@dataclass
class ParsedPdf:
    full_text: str
    page_texts: list[str]
    total_pages: int
    pdf_truncated: bool
    is_scanned: bool
    selected_pages: list[int] = field(default_factory=list)


def score_page_signal(text: str) -> float:
    """Score a single PDF page by financial & SEBI materiality keyword density."""
    if not text or len(text.strip()) < 30:
        return 0.0
    score = 0.0
    for pattern, weight in SIGNAL_KEYWORD_WEIGHTS:
        matches = pattern.findall(text)
        if matches:
            # Cap repeated hits of the same pattern so a glossary page doesn't dominate
            score += weight * min(len(matches), 4)
    return round(score, 2)


def select_high_signal_pages(
    all_page_texts: list[str],
    max_pages: int = 10,
    lead_pages: int = 3,
) -> tuple[list[int], bool]:
    """
    Smart Page Ranking for long PDFs:
    - If total pages <= max_pages: keep all pages.
    - Otherwise: always keep first `lead_pages` (cover letter + SEBI Reg 30 Annexure A),
      then pick the top `(max_pages - lead_pages)` highest-signal remaining pages
      and return 1-based page numbers in ascending order.
    """
    total = len(all_page_texts)
    if total == 0:
        return [], False
    if total <= max_pages:
        return list(range(1, total + 1)), False

    lead = min(lead_pages, max_pages, total)
    kept_indices: set[int] = set(range(lead))

    remaining_budget = max_pages - lead
    if remaining_budget > 0:
        scored = [
            (score_page_signal(all_page_texts[idx]), idx)
            for idx in range(lead, total)
        ]
        # Sort by highest score descending, break ties by earlier page index
        scored.sort(key=lambda pair: (-pair[0], pair[1]))
        for _, idx in scored[:remaining_budget]:
            kept_indices.add(idx)

    selected = sorted(idx + 1 for idx in kept_indices)
    return selected, True


async def download_and_parse_pdf(pdf_url: str) -> ParsedPdf:
    """Download an official NSE PDF and extract text using Smart Page Ranking."""
    settings = get_settings()
    async with httpx.AsyncClient(
        headers=NSE_HEADERS,
        follow_redirects=True,
        timeout=settings.pdf_timeout_seconds,
    ) as client:
        resp = await client.get(pdf_url)
        resp.raise_for_status()
        content = resp.content

    if len(content) > settings.max_pdf_bytes:
        raise ValueError(f"PDF exceeds max size ({len(content)} > {settings.max_pdf_bytes} bytes)")

    reader = PdfReader(BytesIO(content))
    total_pages = len(reader.pages)
    scan_limit = min(total_pages, MAX_SCAN_PAGES)

    all_page_texts: list[str] = [
        (reader.pages[i].extract_text() or "").strip() for i in range(scan_limit)
    ]

    selected_pages, truncated_by_budget = select_high_signal_pages(
        all_page_texts,
        max_pages=settings.max_pdf_pages,
        lead_pages=3,
    )
    pdf_truncated = truncated_by_budget or (total_pages > scan_limit)

    selected_texts = [all_page_texts[p - 1] for p in selected_pages]
    combined = "\n\n".join(
        f"[Page {p}]\n{txt}"
        for p, txt in zip(selected_pages, selected_texts)
        if txt
    ).strip()

    is_scanned = len(combined) < 40
    return ParsedPdf(
        full_text=combined,
        page_texts=selected_texts,
        total_pages=total_pages,
        pdf_truncated=pdf_truncated,
        is_scanned=is_scanned,
        selected_pages=selected_pages,
    )
