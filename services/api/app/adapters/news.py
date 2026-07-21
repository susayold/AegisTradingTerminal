from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

import feedparser
import httpx
from dateutil import parser as date_parser


OFFICIAL_FEEDS = (
    ("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("European Central Bank", "https://www.ecb.europa.eu/rss/press.html"),
    ("Bank for International Settlements", "https://www.bis.org/doclist/all_pressrels.rss"),
)


def _safe_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        result = date_parser.parse(value)
        return result if result.tzinfo else result.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _record(source: str, title: str, url: str, snippet: str, published: str | None, discovery: str) -> dict[str, Any]:
    normalized = f"{source}|{title.strip()}|{url.strip()}"
    return {
        "source": source[:128],
        "title": title.strip()[:1000],
        "url": url.strip(),
        "snippet": snippet.strip()[:2000],
        "published_at": _safe_datetime(published),
        "retrieved_at": datetime.now(timezone.utc),
        "content_hash": hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
        "discovery_source": discovery,
    }


async def fetch_official_feeds() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=10, follow_redirects=True, headers={"User-Agent": "AegisDecisionSupport/0.1"}) as client:
        for source, url in OFFICIAL_FEEDS:
            try:
                response = await client.get(url)
                response.raise_for_status()
                feed = feedparser.parse(response.content)
                for entry in feed.entries[:15]:
                    records.append(
                        _record(
                            source,
                            entry.get("title", "Untitled"),
                            entry.get("link", url),
                            entry.get("summary", ""),
                            entry.get("published") or entry.get("updated"),
                            "OFFICIAL_RSS",
                        )
                    )
            except Exception:
                continue
    return records


async def fetch_gdelt(query: str, max_records: int = 25) -> list[dict[str, Any]]:
    params = {
        "query": query,
        "mode": "artlist",
        "maxrecords": min(max_records, 50),
        "timespan": "1week",
        "sort": "datedesc",
        "format": "json",
    }
    try:
        async with httpx.AsyncClient(timeout=12, follow_redirects=True, headers={"User-Agent": "AegisDecisionSupport/0.1"}) as client:
            response = await client.get("https://api.gdeltproject.org/api/v2/doc/doc", params=params)
            response.raise_for_status()
            payload = response.json()
    except Exception:
        return []
    records: list[dict[str, Any]] = []
    for article in payload.get("articles", [])[:max_records]:
        url = article.get("url", "")
        if not url.startswith(("http://", "https://")):
            continue
        records.append(
            _record(
                article.get("domain", "GDELT discovery"),
                article.get("title", "Untitled"),
                url,
                "GDELT discovery metadata; verify at source URL.",
                article.get("seendate"),
                "GDELT_DISCOVERY",
            )
        )
    return records

