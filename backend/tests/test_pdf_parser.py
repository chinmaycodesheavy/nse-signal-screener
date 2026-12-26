from __future__ import annotations

from app.services.pdf_parser import score_page_signal, select_high_signal_pages


def test_smart_page_ranking_captures_buried_financial_pages():
    pages = ["Routine boilerplate director list and registered office address."] * 50
    # Bury critical financial/order details deep inside the 50-page document
    pages[24] = "Annexure A: Consideration of Rs. 1,450 crore for acquisition of subsidiary. Consolidated EBITDA margin 22%."
    pages[41] = "Consolidated Statement of Profit & Loss: Revenue Rs. 4,200 crore, Net Profit Rs. 580 crore, FY27 Guidance."

    selected, truncated = select_high_signal_pages(pages, max_pages=10, lead_pages=3)
    assert truncated is True
    assert len(selected) == 10
    # Always keeps lead pages 1, 2, 3
    assert {1, 2, 3}.issubset(set(selected))
    # Must surface buried high-signal pages 25 and 42 (1-based)
    assert 25 in selected
    assert 42 in selected
    # Returned in ascending page order
    assert selected == sorted(selected)


def test_short_pdf_keeps_all_pages_untruncated():
    pages = ["Page 1", "Page 2", "Page 3", "Page 4"]
    selected, truncated = select_high_signal_pages(pages, max_pages=10)
    assert truncated is False
    assert selected == [1, 2, 3, 4]


def test_score_page_signal_ranks_financial_page_above_filler():
    filler = "Notice is hereby given that the Annual General Meeting will be held via video conferencing."
    financial = "Annexure A: Order value of Rs. 850 crore for capex expansion and consolidated revenue impact."
    assert score_page_signal(financial) > score_page_signal(filler)
