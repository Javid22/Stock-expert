"""
Expert Formatter Module
========================
Formats the expert stock analysis into a visually rich Telegram message.
"""

import logging
from datetime import datetime, timezone, timedelta

from stock_analyzer import MarketSnapshot

logger = logging.getLogger("stock-bot.expert-formatter")

# Sentiment emoji mapping
SENTIMENT_EMOJI = {
    "Bullish": "🟢 BULLISH 📈",
    "Bearish": "🔴 BEARISH 📉",
    "Neutral": "🟡 NEUTRAL ➡️",
}


def _esc(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    # List of characters that MUST be escaped in MarkdownV2
    special = r"\_*[]()~`>#+-=|{}.!"
    return "".join(f"\\{c}" if c in special else c for c in str(text))


def format_expert_telegram(snapshot: MarketSnapshot, analysis: dict) -> str:
    """
    Build a rich Telegram MarkdownV2 message from the expert analysis.
    """
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)
    date_str = now.strftime("%A, %B %d, %Y")
    time_str = now.strftime("%I:%M %p IST")

    sentiment = analysis.get("sentiment", "Neutral")
    sentiment_display = SENTIMENT_EMOJI.get(sentiment, f"⚪ {sentiment}")

    lines: list[str] = []

    # ---- Header ----
    lines.append("🏦 *STOCK EXPERT \\| DAILY ANALYSIS*")
    lines.append(f"📅 {_esc(date_str)} • {_esc(time_str)}")
    lines.append("")
    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # ---- Nifty 50 ----
    nifty_emoji = "📈" if snapshot.nifty_50_change >= 0 else "📉"
    lines.append("")
    lines.append(f"*NIFTY 50:* {_esc(str(snapshot.nifty_50_value))} {nifty_emoji} {_esc(str(snapshot.nifty_50_change))}%")
    lines.append(f"Market Breadth: 🟢 {snapshot.market_breadth_positive} up \\| 🔴 {snapshot.market_breadth_negative} down")
    lines.append(f"Sentiment: {_esc(sentiment_display)}")
    lines.append("")

    # ---- Market Overview ----
    overview = analysis.get("market_overview", "")
    if overview:
        lines.append(f"_{_esc(overview)}_")
        lines.append("")

    # ---- Nifty Analysis ----
    nifty_analysis = analysis.get("nifty_analysis", "")
    if nifty_analysis:
        lines.append(f"_{_esc(nifty_analysis)}_")
        lines.append("")

    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # ---- Top Gainers ----
    gainers = analysis.get("top_gainers_analysis", [])
    if gainers:
        lines.append("")
        lines.append("*🚀 TOP GAINERS \\- WHY THEY WON*")
        lines.append("")
        for i, g in enumerate(gainers, 1):
            company = g.get("company", "Unknown")
            change = g.get("change", "")
            reason = g.get("reason", "")
            outlook = g.get("outlook", "")
            lines.append(f"*{i}\\. {_esc(company)}* {_esc(change)}")
            lines.append(f"   💡 {_esc(reason)}")
            if outlook:
                lines.append(f"   🔮 _{_esc(outlook)}_")
            lines.append("")

    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # ---- Top Losers ----
    losers = analysis.get("top_losers_analysis", [])
    if losers:
        lines.append("")
        lines.append("*📉 TOP LOSERS \\- WHY THEY FELL*")
        lines.append("")
        for i, l in enumerate(losers, 1):
            company = l.get("company", "Unknown")
            change = l.get("change", "")
            reason = l.get("reason", "")
            outlook = l.get("outlook", "")
            lines.append(f"*{i}\\. {_esc(company)}* {_esc(change)}")
            lines.append(f"   ⚠️ {_esc(reason)}")
            if outlook:
                lines.append(f"   🔮 _{_esc(outlook)}_")
            lines.append("")

    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # ---- Sector Insight ----
    sector_insight = analysis.get("sector_insight", "")
    if sector_insight:
        lines.append("")
        lines.append("*🏭 SECTOR INSIGHT*")
        lines.append(f"{_esc(sector_insight)}")
        lines.append("")

    # ---- Money Making Tip ----
    tip = analysis.get("money_making_tip", "")
    if tip:
        lines.append("*💰 EXPERT TIP*")
        lines.append(f"_{_esc(tip)}_")
        lines.append("")

    # ---- Risk Warning ----
    risk = analysis.get("risk_warning", "")
    if risk:
        lines.append("*⚠️ RISK ALERT*")
        lines.append(f"{_esc(risk)}")
        lines.append("")

    # ---- Investment Recommendation ----
    inv_rec = analysis.get("investment_recommendation")
    if inv_rec and inv_rec.get("stock") and inv_rec.get("stock") != "N/A":
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append("")
        lines.append("*🎯 TOP STOCK TO BUY*")
        lines.append(f"*Stock:* {_esc(inv_rec.get('stock', ''))}")
        lines.append(f"*Why:* {_esc(inv_rec.get('rationale', ''))}")
        lines.append(f"*Stop\\-Loss Strategy:* {_esc(inv_rec.get('stop_loss', ''))}")
        lines.append("")

    # ---- Footer ----
    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")
    lines.append("🤖 _AI Stock Expert \\| Not financial advice_")

    message = "\n".join(lines)
    logger.info("Expert message formatted (%d chars)", len(message))
    return message


def format_expert_plain(snapshot: MarketSnapshot, analysis: dict) -> str:
    """Plain text fallback for the expert analysis."""
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)
    date_str = now.strftime("%A, %B %d, %Y %I:%M %p IST")

    lines: list[str] = [
        "=" * 55,
        "STOCK EXPERT | DAILY ANALYSIS",
        date_str,
        "=" * 55,
        "",
        f"NIFTY 50: {snapshot.nifty_50_value} ({snapshot.nifty_50_change}%)",
        f"Breadth: {snapshot.market_breadth_positive} up | {snapshot.market_breadth_negative} down",
        f"Sentiment: {analysis.get('sentiment', 'Neutral')}",
        "",
        analysis.get("market_overview", ""),
        "",
    ]

    gainers = analysis.get("top_gainers_analysis", [])
    if gainers:
        lines.append("--- TOP GAINERS ---")
        for g in gainers:
            lines.append(f"  {g.get('company','?')} ({g.get('change','')}): {g.get('reason','')}")
        lines.append("")

    losers = analysis.get("top_losers_analysis", [])
    if losers:
        lines.append("--- TOP LOSERS ---")
        for l in losers:
            lines.append(f"  {l.get('company','?')} ({l.get('change','')}): {l.get('reason','')}")
        lines.append("")

    tip = analysis.get("money_making_tip", "")
    if tip:
        lines.append(f"EXPERT TIP: {tip}")
        lines.append("")

    risk = analysis.get("risk_warning", "")
    if risk:
        lines.append(f"RISK ALERT: {risk}")
        lines.append("")

    inv_rec = analysis.get("investment_recommendation")
    if inv_rec and inv_rec.get("stock") and inv_rec.get("stock") != "N/A":
        lines.append("--- TOP STOCK TO BUY ---")
        lines.append(f"Stock: {inv_rec.get('stock', '')}")
        lines.append(f"Why: {inv_rec.get('rationale', '')}")
        lines.append(f"Stop-Loss Strategy: {inv_rec.get('stop_loss', '')}")
        lines.append("")

    lines.append("=" * 55)
    return "\n".join(lines)
