"""
Formatter module.
Converts the MarketSummary into a clean Telegram-compatible message
using Telegram's MarkdownV2 formatting.
"""

import logging
from datetime import datetime, timezone, timedelta

from summarizer import MarketSummary

logger = logging.getLogger("stock-bot.formatter")

# Sentiment emoji mapping
SENTIMENT_EMOJI = {
    "Bullish": "🟢 Bullish 📈",
    "Bearish": "🔴 Bearish 📉",
    "Neutral": "🟡 Neutral ➡️",
}


def _escape_md(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    special_chars = r"_*[]()~`>#+-=|{}.!"
    escaped = ""
    for char in text:
        if char in special_chars:
            escaped += f"\\{char}"
        else:
            escaped += char
    return escaped


def format_telegram_message(summary: MarketSummary) -> str:
    """
    Format a MarketSummary into a visually appealing Telegram message.
    Uses MarkdownV2 parse mode.
    """
    # Date header (IST for Indian markets, adjust as needed)
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)
    date_str = now.strftime("%A, %B %d, %Y")
    time_str = now.strftime("%I:%M %p IST")

    sentiment_display = SENTIMENT_EMOJI.get(summary.sentiment, f"⚪ {summary.sentiment}")

    lines: list[str] = []

    # ---- Header ----
    lines.append(f"📊 *DAILY STOCK MARKET UPDATE*")
    lines.append(f"📅 {_escape_md(date_str)}")
    lines.append(f"🕐 {_escape_md(time_str)}")
    lines.append("")
    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━")
    lines.append("")

    # ---- Sentiment ----
    lines.append(f"*MARKET SENTIMENT:* {_escape_md(sentiment_display)}")
    if summary.sentiment_reason:
        lines.append(f"_{_escape_md(summary.sentiment_reason)}_")
    lines.append("")

    # ---- Key Highlights ----
    lines.append("*📌 KEY HIGHLIGHTS*")
    lines.append("")
    for i, bullet in enumerate(summary.bullets, 1):
        lines.append(f"  {i}\\. {_escape_md(bullet)}")
    lines.append("")

    # ---- Key Drivers ----
    if summary.key_drivers:
        lines.append("*🔑 KEY DRIVERS*")
        lines.append("")
        for driver in summary.key_drivers:
            lines.append(f"  • {_escape_md(driver)}")
        lines.append("")

    # ---- Market Outlook ----
    if summary.market_outlook:
        lines.append("*🔮 MARKET OUTLOOK*")
        lines.append("")
        lines.append(_escape_md(summary.market_outlook))
        lines.append("")

    # ---- Footer ----
    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━")
    lines.append("🤖 _Powered by AI \\| Daily Stock Expert_")

    message = "\n".join(lines)
    logger.info("Formatted Telegram message (%d chars)", len(message))
    return message


def format_plain_text(summary: MarketSummary) -> str:
    """
    Format a MarketSummary as plain text (for logging / fallback).
    """
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)
    date_str = now.strftime("%A, %B %d, %Y %I:%M %p IST")

    lines: list[str] = [
        "=" * 50,
        "DAILY STOCK MARKET UPDATE",
        date_str,
        "=" * 50,
        "",
        f"SENTIMENT: {summary.sentiment}",
        f"Reason: {summary.sentiment_reason}",
        "",
        "KEY HIGHLIGHTS:",
    ]
    for i, bullet in enumerate(summary.bullets, 1):
        lines.append(f"  {i}. {bullet}")

    if summary.key_drivers:
        lines.append("")
        lines.append("KEY DRIVERS:")
        for driver in summary.key_drivers:
            lines.append(f"  - {driver}")

    if summary.market_outlook:
        lines.append("")
        lines.append("MARKET OUTLOOK:")
        lines.append(f"  {summary.market_outlook}")

    lines.append("")
    lines.append("=" * 50)
    return "\n".join(lines)
