"""
News scraper module.
Fetches stock market news from multiple free sources:
  - Yahoo Finance RSS
  - Google News RSS (business/markets)
  - MoneyControl RSS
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


# --------------- RSS Feed URLs ---------------
FEEDS: list[dict] = [
    {
        "name": "Yahoo Finance – Markets",
        "url": "https://finance.yahoo.com/news/rssindex",
    },
    {
        "name": "Google News – Business",
        "url": "https://news.google.com/rss/topics/CAAqJggKIiBDQkFTRWdvSUwyMHZNRGx6TVdZU0FtVnVHZ0pWVXlnQVAB?hl=en-US&gl=US&ceid=US:en",
    },
    {
        "name": "MoneyControl – Markets",
        "url": "https://www.moneycontrol.com/rss/marketreports.xml",
    },
    {
        "name": "Economic Times – Markets",
        "url": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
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
                )
            )
    except ET.ParseError as exc:
        logger.warning("Failed to parse RSS from %s: %s", source_name, exc)
    return items


def _fetch_feed(feed: dict) -> list[NewsItem]:
    """Fetch a single RSS feed with retry logic."""
    name = feed["name"]
    url = feed["url"]

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            logger.info("Fetching feed: %s (attempt %d)", name, attempt)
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


def fetch_all_news() -> list[NewsItem]:
    """
    Fetch news from all configured RSS feeds.
    De-duplicates by title (case-insensitive) and caps at MAX_HEADLINES.
    """
    all_items: list[NewsItem] = []
    seen_titles: set[str] = set()

    for feed in FEEDS:
        items = _fetch_feed(feed)
        for item in items:
            key = item.title.lower().strip()
            if key not in seen_titles:
                seen_titles.add(key)
                all_items.append(item)

    # Sort by source diversity then limit
    logger.info("Collected %d unique headlines from %d feeds", len(all_items), len(FEEDS))
    return all_items[: config.MAX_HEADLINES]


# --------------- Convenience ---------------

def format_news_for_llm(items: list[NewsItem]) -> str:
    """
    Convert a list of NewsItem objects into a single text block
    suitable for LLM summarization.
    """
    if not items:
        return "No news articles were retrieved today."

    lines: list[str] = []
    for idx, item in enumerate(items, 1):
        entry = f"{idx}. [{item.source}] {item.title}"
        if item.summary:
            entry += f"\n   Summary: {item.summary}"
        lines.append(entry)

    return "\n\n".join(lines)
