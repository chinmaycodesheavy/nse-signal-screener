from __future__ import annotations

from datetime import datetime, timezone

from app.schemas.filing import RawAnnouncement
from app.services.extractor import verify_evidence_quote
from app.services.noise_filter import apply_rule_filter


def _ann(subject: str, category: str = "") -> RawAnnouncement:
    return RawAnnouncement(
        source_filing_id="nse:TEST:1",
        symbol="TEST",
        company_name="Test Ltd",
        announced_at=datetime.now(timezone.utc),
        raw_subject=subject,
        raw_category=category,
    )


def test_rule_filter_catches_compliance_noise():
    noise_cases = [
        ("Intimation regarding closure of Trading Window", "Trading Window"),
        ("Intimation regarding Loss of Share Certificate", "Loss of Share Certificates"),
        ("Submission of Newspaper Publication of financial results", "Newspaper Publication"),
        ("Compliance Certificate under Regulation 74(5) of SEBI DP Regs", "General Updates"),
        ("Statement of Investor Complaints for Q3", "Investor Grievance"),
        ("Scrutinizer's Report on Postal Ballot", "Shareholders meeting"),
    ]
    for subj, cat in noise_cases:
        res = apply_rule_filter(_ann(subj, cat))
        assert res is not None, f"Expected noise rule match for: {subj}"
        assert res.is_signal is False
        assert res.impact_level == "NOISE"


def test_rule_filter_passes_material_events_through():
    signal_cases = [
        ("Company has bagged new orders worth Rs. 1,150 crore across T&D business", "Bagging/Receiving of Orders/Contracts"),
        ("Board approves Rs. 600 Cr greenfield capex expansion in Gujarat", "Capacity addition"),
        ("SEBI adjudication order imposing penalty of Rs. 25 lakh", "Action(s) taken or orders passed"),
    ]
    for subj, cat in signal_cases:
        assert apply_rule_filter(_ann(subj, cat)) is None


def test_verify_evidence_quote_grounding():
    pdf_text = (
        "[Page 1]\n"
        "KEC International Limited has secured new orders of Rs. 1,150 crores across its various businesses."
    )
    assert verify_evidence_quote(
        "KEC International Limited has secured new orders of Rs. 1,150 crores across its various businesses.",
        pdf_text,
    )
    assert not verify_evidence_quote(
        "KEC International Limited has secured new orders of Rs. 9,999 crores.",
        pdf_text,
    )
