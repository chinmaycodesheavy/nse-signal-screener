"""
Phase 0 Spike: Test fetching live corporate announcements from NSE (primary)
and BSE (cloud-friendly fallback), then download & parse 1 sample PDF attachment.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from io import BytesIO

import httpx
from pypdf import PdfReader

NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
}

BSE_HEADERS = {
    "User-Agent": NSE_HEADERS["User-Agent"],
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.bseindia.com",
    "Referer": "https://www.bseindia.com/",
}


async def test_nse_announcements() -> list[dict]:
    print("=" * 72)
    print("1. Testing NSE Corporate Announcements API")
    print("=" * 72)
    async with httpx.AsyncClient(headers=NSE_HEADERS, follow_redirects=True, timeout=20.0) as client:
        # Warm up session cookies via homepage
        home = await client.get("https://www.nseindia.com/")
        print(f"NSE homepage warmup status: {home.status_code}, cookies: {len(client.cookies)}")

        resp = await client.get("https://www.nseindia.com/api/corporate-announcements?index=equities")
        print(f"NSE announcements API status: {resp.status_code}")
        resp.raise_for_status()
        data = resp.json()
        print(f"Fetched {len(data)} NSE announcements. Top 5:")
        for item in data[:5]:
            print(
                f"  - [{item.get('symbol')}] {item.get('desc')} | "
                f"dt={item.get('an_dt')} | pdf={item.get('attchmntFile')}"
            )
        return data


async def test_bse_announcements() -> list[dict]:
    print("\n" + "=" * 72)
    print("2. Testing BSE Corporate Announcements API (Fallback)")
    print("=" * 72)
    today = datetime.now()
    start = (today - timedelta(days=2)).strftime("%Y%m%d")
    end = today.strftime("%Y%m%d")
    url = (
        "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"
        f"?pageno=1&strCat=-1&strPrevDate={start}&strScrip=&strSearch=P&strToDate={end}&strType=C&subcategory=-1"
    )
    async with httpx.AsyncClient(headers=BSE_HEADERS, follow_redirects=True, timeout=20.0) as client:
        resp = await client.get(url)
        print(f"BSE announcements API status: {resp.status_code}")
        resp.raise_for_status()
        payload = resp.json()
        rows = payload.get("Table") or []
        print(f"Fetched {len(rows)} BSE announcements. Top 5:")
        for item in rows[:5]:
            print(
                f"  - [{item.get('SLONGNAME')}] {item.get('NEWSSUB')[:75]} | "
                f"pdf={item.get('ATTACHMENTNAME')}"
            )
        return rows


async def test_pdf_download(pdf_url: str) -> None:
    print("\n" + "=" * 72)
    print(f"3. Testing PDF Download & Text Extraction: {pdf_url}")
    print("=" * 72)
    async with httpx.AsyncClient(headers=NSE_HEADERS, follow_redirects=True, timeout=20.0) as client:
        resp = await client.get(pdf_url)
        print(f"PDF status: {resp.status_code}, size: {len(resp.content):,} bytes")
        resp.raise_for_status()
        reader = PdfReader(BytesIO(resp.content))
        print(f"Pages: {len(reader.pages)}")
        page1 = (reader.pages[0].extract_text() or "").strip() if reader.pages else ""
        print(f"Page 1 preview ({len(page1)} chars):\n{page1[:500]}")


async def main() -> None:
    sample_pdf_url: str | None = None

    try:
        nse_rows = await test_nse_announcements()
        for row in nse_rows:
            pdf = row.get("attchmntFile")
            if pdf and str(pdf).lower().endswith(".pdf"):
                sample_pdf_url = pdf
                break
    except Exception as exc:
        print(f"[WARN] NSE announcements test failed: {type(exc).__name__}: {exc}")

    try:
        bse_rows = await test_bse_announcements()
        if not sample_pdf_url:
            for row in bse_rows:
                att = row.get("ATTACHMENTNAME")
                if att and str(att).lower().endswith(".pdf"):
                    sample_pdf_url = f"https://www.bseindia.com/xml-data/corpfiling/AttachLive/{att}"
                    break
    except Exception as exc:
        print(f"[WARN] BSE announcements test failed: {type(exc).__name__}: {exc}")

    if sample_pdf_url:
        try:
            await test_pdf_download(sample_pdf_url)
        except Exception as exc:
            print(f"[WARN] PDF download/parse failed: {type(exc).__name__}: {exc}")
    else:
        print("\n[WARN] No sample PDF URL found to test.")


if __name__ == "__main__":
    asyncio.run(main())
