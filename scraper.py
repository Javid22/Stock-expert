"""
News scraper module.
Fetches stock market news from multiple free sources:
  - MoneyControl RSS        (India)
  - Economic Times RSS      (India)
  - Yahoo Finance RSS       (World)
  - Google News RSS         (World)

News is always returned in order: Indian sources first, then World sources.
"""

import time
import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone

import requests

import config

logger = logging.getLogger("stock-bot.scraper")


@dataclass
class NewsItem:
    """Represents a single news headline."""
    title: str
    summary: str = ""
    source: str = ""
    url: str = ""
    published: str = ""
    region: str = "world"   # 'india' | 'world'


# --------------- RSS Feed URLs ---------------
# region='india' feeds are fetched first and appear first in the report.
FEEDS: list[dict] = [
    # ── Indian Sources (priority) ──────────────────────────────────────────
    {
        "name": "MoneyControl – Markets",
        "url": "https://www.moneycontrol.com/rss/marketreports.xml",
        "region": "india",
    },
    {
        "name": "Economic Times – Markets",
        "url": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
        "region": "india",
    },
    {
        "name": "Business Standard – Markets",
        "url": "https://www.business-standard.com/rss/markets-106.rss",
        "region": "india",
    },
    # ── World / Global Sources ─────────────────────────────────────────────
    {
        "name": "Yahoo Finance – Markets",
        "url": "https://finance.yahoo.com/news/rssindex",
        "region": "world",
    },
    {
        "name": "Google News – Business",
        "url": "https://news.google.com/rss/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx6TVdZU0FtVnVHZ0pWVXlnQVAB?hl=en-US&gl=US&ceid=US:en",
        "region": "world",
    },
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
}


def _parse_rss(xml_text: str, source_name: str) -> list[NewsItem]:
    """Parse an RSS XML string into a list of NewsItem objects."""
    items: list[NewsItem] = []
    try:
        root = ET.fromstring(xml_text)
        # Standard RSS 2.0 structure: rss > channel > item
        for item_el in root.iter("item"):
            title_el = item_el.find("title")
            desc_el = item_el.find("description")
            link_el = item_el.find("link")
            pub_el = item_el.find("pubDate")

            title = (title_el.text or "").strip() if title_el is not None else ""
            if not title:
                continue

            summary = (desc_el.text or "").strip() if desc_el is not None else ""
            # Strip HTML tags from summary (simple approach)
            import re
            summary = re.sub(r"<[^>]+>", "", summary).strip()
            # Truncate overly long summaries
            if len(summary) > 500:
                summary = summary[:497] + "..."

            items.append(
                NewsItem(
                    title=title,
                    summary=summary,
                    source=source_name,
                    url=(link_el.text or "").strip() if link_el is not None else "",
                    published=(pub_el.text or "").strip() if pub_el is not None else "",
                    region=_current_region,   # injected by _fetch_feed
                )
            )
    except ET.ParseError as exc:
        logger.warning("Failed to parse RSS from %s: %s", source_name, exc)
    return items


def _fetch_feed(feed: dict) -> list[NewsItem]:
    """Fetch a single RSS feed with retry logic."""
    name = feed["name"]
    url = feed["url"]
    region = feed.get("region", "world")

    # Make the region available inside _parse_rss via a module-level variable
    # (simple approach – scraping is single-threaded).
    global _current_region
    _current_region = region

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            logger.info("Fetching feed [%s]: %s (attempt %d)", region.upper(), name, attempt)
            resp = requests.get(
                url, headers=HEADERS, timeout=config.REQUEST_TIMEOUT
            )
            resp.raise_for_status()
            return _parse_rss(resp.text, name)
        except requests.RequestException as exc:
            logger.warning(
                "Feed %s attempt %d failed: %s", name, attempt, exc
            )
            if attempt < config.MAX_RETRIES:
                time.sleep(config.RETRY_DELAY_SECONDS)
    logger.error("All attempts exhausted for feed: %s", name)
    return []


# Module-level sentinel used to pass region into _parse_rss
_current_region: str = "world"


def fetch_all_news() -> list[NewsItem]:
    """
    Fetch news from all configured RSS feeds.
    De-duplicates by title (case-insensitive) and caps at MAX_HEADLINES.
    Returns Indian news first, followed by World news.
    """
    india_items: list[NewsItem] = []
    world_items: list[NewsItem] = []
    seen_titles: set[str] = set()

    for feed in FEEDS:
        items = _fetch_feed(feed)
        region = feed.get("region", "world")
        bucket = india_items if region == "india" else world_items
        for item in items:
            key = item.title.lower().strip()
            if key not in seen_titles:
                seen_titles.add(key)
                bucket.append(item)

    logger.info(
        "Collected %d Indian + %d World = %d unique headlines from %d feeds",
        len(india_items), len(world_items), len(india_items) + len(world_items), len(FEEDS),
    )

    # Indian news always comes first, then World news, capped at MAX_HEADLINES
    combined = india_items + world_items
    return combined[: config.MAX_HEADLINES]


# --------------- Convenience ---------------

def format_news_for_llm(items: list[NewsItem]) -> str:
    """
    Convert a list of NewsItem objects into a single text block
    suitable for LLM summarization.
    Indian news is presented first under its own section header,
    followed by World news — so the LLM understands the priority.
    """
    if not items:
        return "No news articles were retrieved today."

    india = [i for i in items if i.region == "india"]
    world  = [i for i in items if i.region != "india"]

    blocks: list[str] = []

    if india:
        blocks.append("=== 🇮🇳 INDIAN MARKET NEWS ===")
        for idx, item in enumerate(india, 1):
            entry = f"{idx}. [{item.source}] {item.title}"
            if item.summary:
                entry += f"\n   Summary: {item.summary}"
            blocks.append(entry)

    if world:
        blocks.append("\n=== 🌐 WORLD MARKET NEWS ===")
        for idx, item in enumerate(world, 1):
            entry = f"{idx}. [{item.source}] {item.title}"
            if item.summary:
                entry += f"\n   Summary: {item.summary}"
            blocks.append(entry)

    return "\n\n".join(blocks)
