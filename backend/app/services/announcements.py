from __future__ import annotations

import hashlib
import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import httpx

from app.schemas.filing import RawAnnouncement

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))

NSE_ANNOUNCEMENTS_URL = "https://www.nseindia.com/api/corporate-announcements?index=equities"
NSE_RSS_URL = "https://nsearchives.nseindia.in/content/RSS/Online_announcements.xml"

NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
}


def _parse_nse_datetime(raw_dt: str | None) -> datetime:
    if not raw_dt:
        return datetime.now(timezone.utc)
    for fmt in ("%d-%b-%Y %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d-%b-%Y"):
        try:
            dt = datetime.strptime(raw_dt.strip(), fmt)
            return dt.replace(tzinfo=IST).astimezone(timezone.utc)
        except ValueError:
            continue
    return datetime.now(timezone.utc)


def _make_source_id(symbol: str, an_dt: str, pdf_url: str | None, subject: str) -> str:
    seed = f"{symbol}|{an_dt}|{pdf_url or subject}"
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:20]
    return f"nse:{symbol}:{digest}"


def _extract_symbol_from_rss(company_name: str, link: str | None) -> str:
    """Best-effort NSE symbol extraction from nsearchives PDF filename or company name."""
    if link:
        m = re.search(r"/corporate/([A-Z0-9&-]{2,20})_\d{14}_", link)
        if m:
            return m.group(1).upper()
    # Fallback: clean uppercase alphanumeric slug from first word(s) of company name
    cleaned = re.sub(r"\b(limited|ltd|india|industries|enterprises|corp|corporation)\b", "", company_name, flags=re.I)
    tokens = re.findall(r"[A-Za-z0-9]+", cleaned)
    return ("".join(tokens)[:16] or "NSE").upper()


async def fetch_nse_rss_announcements(limit: int = 50) -> list[RawAnnouncement]:
    """Cloud-friendly fallback using NSE's official nsearchives RSS XML feed."""
    rss_headers = {
        **NSE_HEADERS,
        "Accept": "application/rss+xml, application/xml, text/xml, */*",
    }
    async with httpx.AsyncClient(
        headers=rss_headers,
        follow_redirects=True,
        timeout=20.0,
    ) as client:
        resp = await client.get(NSE_RSS_URL)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)

    announcements: list[RawAnnouncement] = []
    for item in root.findall("./channel/item")[:limit]:
        company_name = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip() or None
        desc_raw = (item.findtext("description") or "").strip()
        pub_date = (item.findtext("pubDate") or "").strip()

        if "|SUBJECT:" in desc_raw:
            raw_subject, raw_category = [p.strip() for p in desc_raw.split("|SUBJECT:", 1)]
        else:
            raw_subject, raw_category = desc_raw, ""

        symbol = _extract_symbol_from_rss(company_name, link)
        pdf_url = link if (link and link.lower().endswith(".pdf")) else None

        announcements.append(
            RawAnnouncement(
                source_filing_id=_make_source_id(symbol, pub_date, link, raw_subject),
                symbol=symbol,
                company_name=company_name or symbol,
                announced_at=_parse_nse_datetime(pub_date),
                raw_subject=raw_subject or company_name or "Corporate Announcement",
                raw_category=raw_category,
                pdf_url=pdf_url,
            )
        )

    logger.info("Fetched %d NSE announcements via nsearchives RSS fallback", len(announcements))
    return announcements


async def fetch_nse_announcements(limit: int = 50) -> list[RawAnnouncement]:
    """
    Fetch recent corporate announcements from NSE.
    Primary: JSON API (`www.nseindia.com`).
    Automatic fallback: Official `nsearchives.nseindia.in` RSS XML feed (cloud-IP friendly).
    """
    try:
        async with httpx.AsyncClient(headers=NSE_HEADERS, follow_redirects=True, timeout=20.0) as client:
            resp = await client.get(NSE_ANNOUNCEMENTS_URL)
            resp.raise_for_status()
            rows = resp.json()

        announcements: list[RawAnnouncement] = []
        for item in rows[:limit]:
            symbol = str(item.get("symbol") or "").strip().upper()
            if not symbol:
                continue

            desc = str(item.get("desc") or "").strip()
            att_text = str(item.get("attchmntText") or "").strip()
            raw_subject = att_text if att_text and len(att_text) > len(desc) else (desc or att_text)
            raw_category = desc
            an_dt = str(item.get("an_dt") or item.get("sort_date") or "").strip()
            pdf_url = item.get("attchmntFile")
            if pdf_url:
                pdf_url = str(pdf_url).strip()
                if not pdf_url.startswith("http"):
                    pdf_url = None

            announcements.append(
                RawAnnouncement(
                    source_filing_id=_make_source_id(symbol, an_dt, pdf_url, raw_subject),
                    symbol=symbol,
                    company_name=str(item.get("sm_name") or symbol).strip(),
                    announced_at=_parse_nse_datetime(an_dt),
                    raw_subject=raw_subject or "Corporate Announcement",
                    raw_category=raw_category,
                    pdf_url=pdf_url,
                )
            )

        logger.info("Fetched %d NSE corporate announcements via JSON API", len(announcements))
        return announcements
    except Exception as exc:
        logger.warning("Primary NSE JSON API failed (%s); falling back to nsearchives RSS feed", exc)
        return await fetch_nse_rss_announcements(limit=limit)
