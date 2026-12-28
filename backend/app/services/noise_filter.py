from __future__ import annotations

import logging
import re

from google import genai
from google.genai import types

from app.config import get_settings
from app.observability import get_tracer
from app.schemas.filing import EventCategory, NoiseClassification, RawAnnouncement

logger = logging.getLogger(__name__)
tracer = get_tracer("nse_noise_filter")

# Stage 1A: Deterministic regex rules for high-confidence compliance noise
NOISE_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\btrading\s+window\b", re.I), "Routine SEBI PIT trading window closure/opening"),
    (re.compile(r"\bloss\s+of\s+share\s+certificate", re.I), "Routine shareholder certificate loss intimation"),
    (re.compile(r"\bduplicate\s+share\s+certificate", re.I), "Routine duplicate share certificate issuance"),
    (re.compile(r"\bnewspaper\s+(publication|advertisement|clipping)", re.I), "Routine newspaper publication copy"),
    (re.compile(r"\breg(?:ulation)?\.?\s*74\s*\(\s*5\s*\)", re.I), "Routine depository compliance certificate Reg 74(5)"),
    (re.compile(r"\binvestor\s+(grievance|complaint)", re.I), "Routine quarterly investor grievance statement"),
    (re.compile(r"\breconciliation\s+of\s+share\s+capital", re.I), "Routine quarterly share capital audit"),
    (re.compile(r"\bclosure\s+of\s+register\s+of\s+members", re.I), "Routine book closure / record date notice"),
    (re.compile(r"\bscrutinizer'?s?\s+report", re.I), "Routine voting scrutinizer report"),
    (re.compile(r"\bchange\s+in\s+(rta|registrar\s+and\s+transfer\s+agent)", re.I), "Routine RTA administrative update"),
    (re.compile(r"\bannual\s+secretarial\s+compliance", re.I), "Routine annual secretarial compliance report"),
    (re.compile(r"\bcopy\s+of\s+advertisement", re.I), "Routine regulatory advertisement copy"),
    (re.compile(r"\bcertificate\s+under\s+reg(?:ulation)?\.?\s*40", re.I), "Routine transfer compliance certificate Reg 40"),
]

# Heuristic signal patterns used only as fallback when no Gemini API key is configured
SIGNAL_HEURISTICS: list[tuple[re.Pattern[str], EventCategory, str]] = [
    (re.compile(r"\b(order|contract|loa|letter\s+of\s+award|work\s+order|bagged|secured)\b", re.I), "ORDER_WIN", "HIGH"),
    (re.compile(r"\b(capex|capacity\s+expansion|greenfield|new\s+plant|commissioned|commercial\s+production)\b", re.I), "CAPEX", "HIGH"),
    (re.compile(r"\b(acqui(?:sition|re)|merger|amalgamation|demerger|joint\s+venture|stake\s+sale|divestment)\b", re.I), "ACQUISITION", "HIGH"),
    (re.compile(r"\b(promoter|pledge|sast|insider\s+trading|open\s+market\s+purchase)\b", re.I), "PROMOTER", "MEDIUM"),
    (re.compile(r"\b(action\(s\)\s+taken|orders?\s+passed|penalty|fine|sebi|usfda|show\s+cause|litigation|search\s+and\s+seizure)\b", re.I), "REGULATORY", "HIGH"),
    (re.compile(r"\b(financial\s+results|quarterly\s+results|audited\s+results|outcome\s+of\s+board\s+meeting)\b", re.I), "EARNINGS", "MEDIUM"),
    (re.compile(r"\b(bonus|stock\s+split|sub-division|buyback|rights\s+issue|qip|preferential\s+issue|dividend)\b", re.I), "CORPORATE_ACTION", "MEDIUM"),
]

CLASSIFIER_SYSTEM_PROMPT = """You are a senior Indian equity research analyst triaging NSE corporate filings.
Your job is strictly to separate HIGH-SIGNAL material business events from routine SEBI compliance noise.

Mark is_signal=true ONLY for events that can materially affect business fundamentals, cash flows, ownership, or risk:
- ORDER_WIN: New orders, contracts, LOAs, project wins.
- CAPEX: Capacity expansion, new plant, commercial production start, major capex approval.
- ACQUISITION: M&A, demerger, stake purchase/sale, joint venture, strategic partnership.
- PROMOTER: Material promoter buying/selling, pledge creation/release, management exit (CEO/CFO/MD resignation).
- REGULATORY: Penalties, fines, USFDA observations/approvals, court/SEBI/tax orders, product approvals/patents.
- EARNINGS: Financial results, revenue/business updates, earnings guidance.
- CORPORATE_ACTION: Buybacks, QIP/fundraise, bonus, stock split, major dividend.

Mark is_signal=false (impact_level="NOISE") for routine compliance noise:
- Trading window closures, loss/duplicate share certificates, newspaper ads, Reg 74(5), investor complaints,
  routine analyst meet intimations without numbers, postal ballot notices, routine ESOP allotments (<0.1% equity),
  change of address/RTA, routine board meeting date intimations.

Never give investment advice or buy/sell ratings."""


def apply_rule_filter(announcement: RawAnnouncement) -> NoiseClassification | None:
    """Fast deterministic pre-filter. Returns NoiseClassification if clearly noise, else None."""
    combined = f"{announcement.raw_category} {announcement.raw_subject}"
    for pattern, reason in NOISE_RULES:
        if pattern.search(combined):
            return NoiseClassification(
                is_signal=False,
                event_category="OTHER",
                impact_level="NOISE",
                reason=reason,
            )
    return None


def _heuristic_classify(announcement: RawAnnouncement) -> NoiseClassification:
    combined = f"{announcement.raw_category} {announcement.raw_subject}"
    for pattern, category, impact in SIGNAL_HEURISTICS:
        if pattern.search(combined):
            return NoiseClassification(
                is_signal=True,
                event_category=category,
                impact_level=impact,  # type: ignore[arg-type]
                reason=f"Matched {category.lower().replace('_', ' ')} disclosure pattern",
            )
    return NoiseClassification(
        is_signal=False,
        event_category="OTHER",
        impact_level="NOISE",
        reason="General/routine corporate update without material trigger",
    )


def classify_announcement(announcement: RawAnnouncement) -> tuple[NoiseClassification, str]:
    """
    Two-tier Stage 1 classifier.
    Returns (NoiseClassification, filter_stage) where filter_stage is one of:
    'rule_noise', 'llm_noise', 'llm_signal', 'heuristic_noise', 'heuristic_signal'.
    """
    with tracer.start_as_current_span("stage1_noise_classifier") as span:
        span.set_attribute("openinference.span.kind", "CHAIN")
        span.set_attribute("nse.symbol", announcement.symbol)
        span.set_attribute("input.value", announcement.raw_subject[:500])

        rule_hit = apply_rule_filter(announcement)
        if rule_hit is not None:
            span.set_attribute("nse.filter_stage", "rule_noise")
            span.set_attribute("nse.is_signal", False)
            span.set_attribute("output.value", rule_hit.reason)
            return rule_hit, "rule_noise"

        settings = get_settings()
        api_key = settings.active_gemini_key
        if not api_key:
            res = _heuristic_classify(announcement)
            stage = "heuristic_signal" if res.is_signal else "heuristic_noise"
            span.set_attribute("nse.filter_stage", stage)
            span.set_attribute("nse.is_signal", res.is_signal)
            span.set_attribute("nse.event_category", res.event_category)
            span.set_attribute("output.value", res.reason)
            return res, stage

        try:
            client = genai.Client(api_key=api_key)
            prompt = (
                f"Company: {announcement.company_name} ({announcement.symbol})\n"
                f"NSE Category: {announcement.raw_category}\n"
                f"Subject: {announcement.raw_subject}\n"
                "Classify whether this filing is material Signal or routine Noise."
            )
            response = client.models.generate_content(
                model=settings.classifier_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=CLASSIFIER_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=NoiseClassification,
                    temperature=0.0,
                ),
            )
            parsed = NoiseClassification.model_validate_json(response.text)
            stage = "llm_signal" if parsed.is_signal else "llm_noise"
            span.set_attribute("nse.filter_stage", stage)
            span.set_attribute("nse.is_signal", parsed.is_signal)
            span.set_attribute("nse.event_category", parsed.event_category)
            span.set_attribute("output.value", parsed.reason)
            return parsed, stage
        except Exception as exc:
            logger.warning("Gemini classifier failed for %s (%s); falling back to heuristic", announcement.symbol, exc)
            res = _heuristic_classify(announcement)
            stage = "heuristic_signal" if res.is_signal else "heuristic_noise"
            span.set_attribute("nse.filter_stage", stage)
            span.set_attribute("nse.is_signal", res.is_signal)
            span.set_attribute("output.value", res.reason)
            return res, stage
