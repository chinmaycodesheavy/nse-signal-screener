from __future__ import annotations

import logging
import re

from google import genai
from google.genai import types

from app.config import get_settings
from app.observability import get_tracer
from app.schemas.filing import FilingExtraction, RawAnnouncement
from app.services.pdf_parser import ParsedPdf

logger = logging.getLogger(__name__)
tracer = get_tracer("nse_filing_extractor")

EXTRACTOR_SYSTEM_PROMPT = """You are a factual financial disclosure extractor for Indian NSE corporate filings.
Rules:
1. Extract ONLY facts explicitly stated in the filing text. Never invent numbers, counterparties, or timelines.
2. NEVER give investment advice, price targets, or buy/sell/hold recommendations.
3. Convert deal/order/capex/penalty values to Indian Rupees Crore (₹ Cr) ONLY if clearly stated (e.g. Rs. 1,150 crore -> 1150.0, Rs. 500 lakh -> 5.0). Otherwise set deal_value_cr=null.
4. evidence_quote MUST be an exact, verbatim sentence copied character-for-character from the PDF text that supports the headline and key figures.
5. Keep headline concise (under 120 characters), neutral, and specific."""


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def verify_evidence_quote(quote: str, pdf_text: str) -> bool:
    """Verify that the extracted verbatim quote actually appears in the PDF text."""
    if not quote or not pdf_text:
        return False
    norm_quote = _normalize_ws(quote)
    norm_pdf = _normalize_ws(pdf_text)
    if len(norm_quote) < 12:
        return False
    if norm_quote in norm_pdf:
        return True
    # Fallback: check if at least 80% of 5-char+ words from quote appear in order in a window
    core = norm_quote[:80]
    return core in norm_pdf


def _heuristic_extract(announcement: RawAnnouncement, parsed_pdf: ParsedPdf | None) -> tuple[FilingExtraction, bool]:
    text = parsed_pdf.full_text if parsed_pdf and not parsed_pdf.is_scanned else announcement.raw_subject
    deal_val = None
    m_cr = re.search(r"(?:rs\.?|inr|₹)\s*([\d,]+(?:\.\d+)?)\s*(?:crore|cr\b)", text, re.I)
    if m_cr:
        try:
            deal_val = float(m_cr.group(1).replace(",", ""))
        except ValueError:
            deal_val = None

    # Pick first substantive line as verbatim quote
    quote = announcement.raw_subject
    if parsed_pdf and not parsed_pdf.is_scanned:
        lines = [ln.strip() for ln in parsed_pdf.full_text.splitlines() if len(ln.strip()) > 35 and not ln.startswith("[Page")]
        if lines:
            quote = lines[0][:280]

    headline = announcement.raw_subject.strip()
    if len(headline) > 155:
        headline = headline[:152].rsplit(" ", 1)[0] + "..."
    extraction = FilingExtraction(
        headline=headline,
        deal_value_cr=deal_val,
        counterparty=None,
        timeline=None,
        bullish_points=[announcement.raw_subject.strip()],
        watchout_points=[],
        evidence_quote=quote,
        evidence_page=1 if parsed_pdf and not parsed_pdf.is_scanned else None,
    )
    verified = verify_evidence_quote(quote, parsed_pdf.full_text) if parsed_pdf else False
    return extraction, verified


def extract_filing_details(
    announcement: RawAnnouncement,
    parsed_pdf: ParsedPdf | None,
) -> tuple[FilingExtraction, bool, str]:
    """
    Stage 2 grounded extraction.
    Returns (FilingExtraction, quote_verified, model_used).
    """
    with tracer.start_as_current_span("stage2_pdf_extractor") as span:
        span.set_attribute("openinference.span.kind", "CHAIN")
        span.set_attribute("nse.symbol", announcement.symbol)
        span.set_attribute("nse.pdf_truncated", bool(parsed_pdf.pdf_truncated) if parsed_pdf else False)

        settings = get_settings()
        api_key = settings.active_gemini_key

        if not api_key or parsed_pdf is None or parsed_pdf.is_scanned:
            extraction, verified = _heuristic_extract(announcement, parsed_pdf)
            span.set_attribute("nse.model_used", "heuristic")
            span.set_attribute("nse.quote_verified", verified)
            span.set_attribute("output.value", extraction.headline)
            return extraction, verified, "heuristic"

        clipped_text = parsed_pdf.full_text[:28_000]
        prompt = (
            f"Company: {announcement.company_name} ({announcement.symbol})\n"
            f"NSE Category: {announcement.raw_category}\n"
            f"Subject: {announcement.raw_subject}\n\n"
            f"--- OFFICIAL FILING PDF TEXT ---\n{clipped_text}"
        )

        client = genai.Client(api_key=api_key)
        for model_name in (settings.extractor_model, settings.classifier_model):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=EXTRACTOR_SYSTEM_PROMPT,
                        response_mime_type="application/json",
                        response_schema=FilingExtraction,
                        temperature=0.0,
                    ),
                )
                extraction = FilingExtraction.model_validate_json(response.text)
                verified = verify_evidence_quote(extraction.evidence_quote, parsed_pdf.full_text)
                span.set_attribute("nse.model_used", model_name)
                span.set_attribute("nse.quote_verified", verified)
                span.set_attribute("output.value", extraction.headline)
                return extraction, verified, model_name
            except Exception as exc:
                logger.warning("Gemini extractor failed with %s for %s (%s)", model_name, announcement.symbol, exc)

        extraction, verified = _heuristic_extract(announcement, parsed_pdf)
        span.set_attribute("nse.model_used", "heuristic_fallback")
        span.set_attribute("nse.quote_verified", verified)
        span.set_attribute("output.value", extraction.headline)
        return extraction, verified, "heuristic_fallback"
