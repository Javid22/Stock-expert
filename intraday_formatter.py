"""
intraday_formatter.py – Telegram Formatter for Intraday Report
==============================================================
Builds a rich, structured Telegram MarkdownV2 message covering:
  1. 🚨 Risk Day Warning (if applicable)
  2. 📊 Market Context block
  3. 🎯 Top Trade Plans (Entry / SL / T1 / T2 / R:R)
  4. 👁️  Watchlist
  5. 💡 Master Insight
  6. 🤖 Footer
"""

import logging
from datetime import datetime, timezone, timedelta

from market_context import MarketContext

logger = logging.getLogger("stock-bot.intraday-formatter")

# ── MarkdownV2 escaping ────────────────────────────────────────────────────────
SPECIAL_CHARS = r"\_*[]()~`>#+-=|{}.!"

def _esc(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    return "".join(f"\\{c}" if c in SPECIAL_CHARS else c for c in str(text))


# ── Emoji maps ─────────────────────────────────────────────────────────────────
DAY_TYPE_EMOJI = {
    "TRENDING_UP":    "🚀 TRENDING UP",
    "TRENDING_DOWN":  "🔻 TRENDING DOWN",
    "RANGE_BOUND":    "↔️ RANGE BOUND",
    "HIGH_VOLATILITY": "⚡ HIGH VOLATILITY",
}
RISK_EMOJI = {
    "LOW":    "🟢 LOW",
    "MEDIUM": "🟡 MEDIUM",
    "HIGH":   "🔴 HIGH",
}
SIGNAL_EMOJI = {"BUY": "🟢 BUY", "SELL": "🔴 SELL"}
CONF_BAR = {
    10: "██████████", 9: "█████████░", 8: "████████░░",
    7:  "███████░░░", 6: "██████░░░░", 5: "█████░░░░░",
}


def _confidence_bar(score: int) -> str:
    return CONF_BAR.get(score, "████░░░░░░")


def format_intraday_telegram(ctx: MarketContext, ai_result: dict) -> str:
    """Build full Telegram MarkdownV2 intraday message."""
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)
    date_str = now.strftime("%A, %d %b %Y")
    time_str = now.strftime("%I:%M %p IST")

    lines: list[str] = []

    # ── 🚨 Risk Day Banner (top priority) ─────────────────────────────────────
    is_risk     = ai_result.get("is_risk_day", False) or ctx.is_risk_day
    risk_msg    = ai_result.get("risk_message", "") or ctx.risk_reason
    avoid_msg   = ai_result.get("avoid_message", "")

    if is_risk:
        lines.append("🚨 *RISK DAY ALERT* 🚨")
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append(f"⚠️ _{_esc(risk_msg)}_")
        if avoid_msg:
            lines.append(f"🚫 _{_esc(avoid_msg)}_")
        lines.append("")

    # ── Header ────────────────────────────────────────────────────────────────
    lines.append("📊 *INTRADAY EXPERT REPORT*")
    lines.append(f"📅 {_esc(date_str)}  •  🕐 {_esc(time_str)}")
    lines.append("")
    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # ── Market Context ────────────────────────────────────────────────────────
    nifty_icon  = "📈" if ctx.nifty_change_pct  >= 0 else "📉"
    bnifty_icon = "📈" if ctx.bank_nifty_change_pct >= 0 else "📉"
    vix_icon    = "🔴" if ctx.india_vix >= 20 else ("🟡" if ctx.india_vix >= 15 else "🟢")

    day_type_display = _esc(DAY_TYPE_EMOJI.get(ctx.market_type, ctx.market_type))
    risk_display     = _esc(RISK_EMOJI.get(ctx.day_risk, ctx.day_risk))
    strategy_display = _esc(ctx.strategy.replace("_", " "))

    lines.append("")
    lines.append("*🌐 MARKET CONTEXT*")
    lines.append(
        f"Nifty 50:    {nifty_icon} {_esc(str(ctx.nifty_value))} "
        f"\\({_esc(f'{ctx.nifty_change_pct:+.2f}%')}\\)"
    )
    lines.append(
        f"Bank Nifty:  {bnifty_icon} {_esc(str(ctx.bank_nifty_value))} "
        f"\\({_esc(f'{ctx.bank_nifty_change_pct:+.2f}%')}\\)"
    )
    lines.append(f"India VIX:   {vix_icon} {_esc(str(ctx.india_vix))}")
    lines.append(f"Global:      {_esc(ctx.global_cue_summary)}")
    lines.append(f"Day Type:    {day_type_display}")
    lines.append(f"Strategy:    📋 {strategy_display}")
    lines.append(f"Risk Level:  {risk_display}")
    lines.append("")

    # ── Day Summary ───────────────────────────────────────────────────────────
    day_summary = ai_result.get("day_summary", "")
    if day_summary:
        lines.append(f"_{_esc(day_summary)}_")
        lines.append("")

    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # ── TOP TRADES ────────────────────────────────────────────────────────────
    top_trades = ai_result.get("top_trades", [])
    if is_risk and ctx.market_type == "HIGH_VOLATILITY":
        lines.append("")
        lines.append("*🚫 NO TRADES TODAY*")
        lines.append("High VIX day — system in capital preservation mode\\.")
        lines.append("_Experts sit on hands when the market is dangerous\\._")
        lines.append("")
    elif top_trades:
        lines.append("")
        lines.append("*🎯 TOP INTRADAY TRADES*")
        lines.append("")

        for i, t in enumerate(top_trades[:5], 1):
            ticker    = t.get("ticker", "?")
            company   = t.get("company", ticker)
            signal    = t.get("signal", "BUY")
            conf      = int(t.get("confidence", 6))
            entry     = t.get("entry", 0)
            sl        = t.get("stop_loss", 0)
            t1        = t.get("target1", 0)
            t2        = t.get("target2", 0)
            sl_pct    = t.get("sl_pct", 0)
            reasoning = t.get("reasoning", "")
            strength  = t.get("strength", "")

            sig_label = SIGNAL_EMOJI.get(signal, signal)
            conf_bar  = _confidence_bar(conf)
            rr        = round((t2 - entry) / (entry - sl), 1) if signal == "BUY" and entry > sl else (
                        round((entry - t2) / (sl - entry), 1) if signal == "SELL" and sl > entry else 2.0
                    ) if t2 else 2.0

            lines.append(f"*{i}\\. {_esc(company)}* \\({_esc(ticker)}\\)")
            lines.append(f"   Signal: {_esc(sig_label)}  \\| Strength: {_esc(strength)}")
            lines.append(f"   Confidence: {_esc(conf_bar)} {conf}/10")
            lines.append(f"   ├ 🟡 Entry:    ₹{_esc(str(entry))}")
            lines.append(f"   ├ 🔴 Stop Loss: ₹{_esc(str(sl))} \\({_esc(f'{sl_pct:.2f}%')} risk\\)")
            lines.append(f"   ├ 🎯 Target 1:  ₹{_esc(str(t1))}")
            lines.append(f"   └ 🏆 Target 2:  ₹{_esc(str(t2))} \\(R:R = 1:{_esc(str(rr))}\\)")
            if reasoning:
                lines.append(f"   💬 _{_esc(reasoning)}_")
            lines.append("")

    else:
        lines.append("")
        lines.append("*ℹ️ NO QUALIFYING SETUPS TODAY*")
        lines.append("_No stocks met all 6 expert criteria today\\. Sit out\\._")
        lines.append("")

    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # ── Watchlist ─────────────────────────────────────────────────────────────
    watchlist = ai_result.get("watchlist", [])
    if watchlist:
        lines.append("")
        lines.append("*👁️ WATCHLIST*")
        for w in watchlist[:3]:
            ticker      = w.get("ticker", "?")
            company     = w.get("company", ticker)
            watch_reason = w.get("watch_reason", "Monitor for setup")
            lines.append(f"• *{_esc(company)}*: _{_esc(watch_reason)}_")
        lines.append("")

    # ── Master Insight ────────────────────────────────────────────────────────
    insight = ai_result.get("master_insight", "")
    if insight:
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")
        lines.append("")
        lines.append("*💡 MASTER INSIGHT*")
        lines.append(f"_{_esc(insight)}_")
        lines.append("")

    # ── Footer ────────────────────────────────────────────────────────────────
    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━━")
    lines.append("🤖 _AI Intraday Expert \\| Rules 70% \\+ AI 30% \\| NOT financial advice_")

    message = "\n".join(lines)
    logger.info("Intraday message formatted (%d chars)", len(message))
    return message


def format_intraday_plain(ctx: MarketContext, ai_result: dict) -> str:
    """Plain text fallback for intraday report."""
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)

    lines = [
        "=" * 55,
        "INTRADAY EXPERT REPORT",
        now.strftime("%A, %d %b %Y %I:%M %p IST"),
        "=" * 55,
        "",
    ]

    if ai_result.get("is_risk_day") or ctx.is_risk_day:
        lines.append("🚨 RISK DAY ALERT 🚨")
        lines.append(ai_result.get("risk_message", ctx.risk_reason))
        lines.append("")

    lines += [
        f"Nifty 50:   {ctx.nifty_value} ({ctx.nifty_change_pct:+.2f}%)",
        f"Bank Nifty: {ctx.bank_nifty_value} ({ctx.bank_nifty_change_pct:+.2f}%)",
        f"India VIX:  {ctx.india_vix}",
        f"Day Type:   {ctx.market_type}  |  Strategy: {ctx.strategy}",
        f"Risk:       {ctx.day_risk}",
        "",
        ai_result.get("day_summary", ""),
        "",
        "--- TOP TRADES ---",
    ]

    for t in ai_result.get("top_trades", []):
        lines.append(
            f"  [{t.get('signal')} | conf={t.get('confidence')}/10] "
            f"{t.get('company')} ({t.get('ticker')}) "
            f"Entry=₹{t.get('entry')} SL=₹{t.get('stop_loss')} T2=₹{t.get('target2')}"
        )
        if t.get("reasoning"):
            lines.append(f"    → {t.get('reasoning')}")

    lines.append("")

    for w in ai_result.get("watchlist", []):
        lines.append(f"  WATCH {w.get('company')}: {w.get('watch_reason')}")

    if ai_result.get("master_insight"):
        lines.append("")
        lines.append(f"INSIGHT: {ai_result['master_insight']}")

    lines.append("=" * 55)
    return "\n".join(lines)
