from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

import httpx
from pypdf import PdfReader

from app.config import get_settings
from app.services.announcements import NSE_HEADERS


@dataclass
class ParsedPdf:
    full_text: str
    page_texts: list[str]
    total_pages: int
    pdf_truncated: bool
    is_scanned: bool


async def download_and_parse_pdf(pdf_url: str) -> ParsedPdf:
    """Download an official NSE PDF with strict size/page bounds and extract text."""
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
    pages_to_read = min(total_pages, settings.max_pdf_pages)
    pdf_truncated = total_pages > settings.max_pdf_pages

    page_texts: list[str] = []
    for idx in range(pages_to_read):
        text = (reader.pages[idx].extract_text() or "").strip()
        page_texts.append(text)

    combined = "\n\n".join(
        f"[Page {i + 1}]\n{txt}" for i, txt in enumerate(page_texts) if txt
    ).strip()

    is_scanned = len(combined) < 40
    return ParsedPdf(
        full_text=combined,
        page_texts=page_texts,
        total_pages=total_pages,
        pdf_truncated=pdf_truncated,
        is_scanned=is_scanned,
    )
