"""
intraday_analyzer.py – Layer 5: AI Decision Layer
===================================================
Takes the rule-filtered signals + trade plans and sends them to
Groq AI for:
  - Filtering weak setups the rules may have missed
  - Explaining the reasoning in plain English
  - Assigning a confidence score (1–10)
  - Ranking top 3–5 trades
  - Risk day commentary

This is the 30% AI layer on top of the 70% rule engine.
"""

import json
import time
import logging

import requests

import config
from market_context import MarketContext
from risk_engine import TradePlan
from signal_engine import TradeSignal

logger = logging.getLogger("stock-bot.intraday-ai")

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

INTRADAY_SYSTEM_PROMPT = """\
You are an elite intraday trader with 20+ years of experience trading Indian equities (NSE).
You think like Goldman Sachs – disciplined, rule-based, and risk-first.

You will receive:
1. Market context (Nifty trend, Bank Nifty trend, VIX, global cues)
2. Rule-filtered trade signals with Entry / SL / Target levels already calculated
3. Watchlist stocks that didn't fully qualify yet

Your job:
Step 1 – Validate each trade setup. Reject weak setups (poor structure, crowded trade, low conviction).
Step 2 – Rank valid trades by confidence (1–10).
Step 3 – For each valid trade, write a 2-sentence expert reasoning.
Step 4 – Identify if today is a RISK day and explain clearly.
Step 5 – Give one master insight for today's session.

Output ONLY valid JSON in this exact format (no markdown fences):
{
  "day_type": "TRENDING_UP | TRENDING_DOWN | RANGE_BOUND | HIGH_VOLATILITY",
  "day_summary": "2–3 sentence summary of today's market environment",
  "is_risk_day": true | false,
  "risk_message": "Clear explanation of the risk if is_risk_day is true. Empty string otherwise.",
  "top_trades": [
    {
      "ticker": "SYMBOL.NS",
      "company": "Company Name",
      "signal": "BUY | SELL",
      "confidence": 8,
      "entry": 0.0,
      "stop_loss": 0.0,
      "target1": 0.0,
      "target2": 0.0,
      "sl_pct": 0.0,
      "reasoning": "Expert 2-sentence reasoning for this trade.",
      "sector": "Sector name",
      "strength": "STRONG | MODERATE"
    }
  ],
  "watchlist": [
    {
      "ticker": "SYMBOL.NS",
      "company": "Company Name",
      "watch_reason": "What to watch for before entering"
    }
  ],
  "master_insight": "One powerful, specific insight for today's trading session.",
  "avoid_message": "If market is HIGH_VOLATILITY: specific reason to stay out. Otherwise empty string."
}

Rules:
- Include only 3–5 top_trades (quality over quantity, like experts).
- watchlist can have 2–3 stocks that almost qualified.
- confidence must be 1–10 (integer). Only include trades with confidence ≥ 6.
- Be specific. No generic advice. Think like you're managing ₹10 crore.
- Output valid JSON only. No extra text outside the JSON.
"""


def _format_context_for_ai(
    ctx: MarketContext,
    plans: list[TradePlan],
    watchlist_signals: list[TradeSignal],
) -> str:
    """Format all data into a compact text block for the AI."""
    lines = []

    # Market Context
    lines.append("=== MARKET CONTEXT ===")
    lines.append(f"Nifty 50:     {ctx.nifty_value} ({ctx.nifty_change_pct:+.2f}%)")
    lines.append(f"Bank Nifty:   {ctx.bank_nifty_value} ({ctx.bank_nifty_change_pct:+.2f}%)")
    lines.append(f"India VIX:    {ctx.india_vix}")
    lines.append(f"Global:       {ctx.global_cue_summary}")
    lines.append(f"Day Type:     {ctx.market_type}")
    lines.append(f"Strategy:     {ctx.strategy}")
    lines.append(f"Day Risk:     {ctx.day_risk}")
    if ctx.is_risk_day:
        lines.append(f"RISK ALERT:   {ctx.risk_reason}")
    lines.append("")

    # Trade Plans from rule engine
    lines.append("=== RULE-FILTERED TRADE SIGNALS ===")
    if not plans:
        lines.append("No actionable signals passed the rule engine today.")
    for p in plans:
        lines.append(
            f"{p.signal} {p.ticker} ({p.company_name}) | Sector: {p.sector}"
            f" | Change: {p.change_pct:+.2f}% | VolRatio: {p.volume_ratio:.1f}x"
            f" | Entry: ₹{p.entry} | SL: ₹{p.stop_loss} ({p.sl_pct:.2f}%)"
            f" | T1: ₹{p.target1} | T2: ₹{p.target2} | R:R=1:{p.rr_ratio}"
            f" | Strength: {p.strength}"
            + (" | NEAR 52W HIGH" if p.near_52w_high else "")
            + (" | NEAR 52W LOW"  if p.near_52w_low  else "")
        )
    lines.append("")

    # Watchlist (WAIT signals)
    lines.append("=== WATCHLIST (NOT YET CONFIRMED) ===")
    if not watchlist_signals:
        lines.append("None.")
    for ws in watchlist_signals[:5]:
        lines.append(
            f"WATCH {ws.ticker} ({ws.company_name}) | Change: {ws.change_pct:+.2f}%"
            f" | Vol: {ws.volume_ratio:.1f}x | Reason waiting: {ws.rejection_reason}"
        )

    return "\n".join(lines)


def _call_groq_intraday(prompt_text: str) -> dict:
    headers = {
        "Authorization": f"Bearer {config.GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.GROQ_MODEL,
        "messages": [
            {"role": "system", "content": INTRADAY_SYSTEM_PROMPT},
            {"role": "user",   "content": prompt_text},
        ],
        "temperature": 0.3,
        "max_tokens":  2500,
        "response_format": {"type": "json_object"},
    }

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            logger.info("Calling Groq AI for intraday analysis (attempt %d)...", attempt)
            resp = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=90)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            logger.info("Groq intraday AI response received.")
            return json.loads(content)
        except requests.exceptions.HTTPError as exc:
            code = exc.response.status_code if exc.response else "?"
            logger.warning("Groq HTTP %s attempt %d: %s", code, attempt, exc)
            if code == 429:
                time.sleep(config.RETRY_DELAY_SECONDS * attempt * 2)
            elif attempt < config.MAX_RETRIES:
                time.sleep(config.RETRY_DELAY_SECONDS)
        except (requests.RequestException, json.JSONDecodeError, KeyError) as exc:
            logger.warning("Groq attempt %d failed: %s", attempt, exc)
            if attempt < config.MAX_RETRIES:
                time.sleep(config.RETRY_DELAY_SECONDS)

    raise RuntimeError("Groq intraday AI failed after all retries.")


def run_intraday_ai(
    ctx: MarketContext,
    plans: list[TradePlan],
    watchlist_signals: list[TradeSignal],
) -> dict:
    """
    Send all data to Groq and return structured intraday AI analysis.
    Falls back gracefully if Groq fails.
    """
    prompt_text = _format_context_for_ai(ctx, plans, watchlist_signals)
    logger.debug("AI prompt (%d chars):\n%s", len(prompt_text), prompt_text[:600])

    try:
        return _call_groq_intraday(prompt_text)
    except RuntimeError as exc:
        logger.error("AI layer failed: %s — using fallback.", exc)
        # Graceful fallback: return a minimal valid structure
        return {
            "day_type":      ctx.market_type,
            "day_summary":   f"Market is {ctx.market_type}. Nifty at {ctx.nifty_value} ({ctx.nifty_change_pct:+.2f}%). "
                             f"Bank Nifty at {ctx.bank_nifty_value} ({ctx.bank_nifty_change_pct:+.2f}%).",
            "is_risk_day":   ctx.is_risk_day,
            "risk_message":  ctx.risk_reason,
            "top_trades":    [
                {
                    "ticker":     p.ticker,
                    "company":    p.company_name,
                    "signal":     str(p.signal),
                    "confidence": 6,
                    "entry":      p.entry,
                    "stop_loss":  p.stop_loss,
                    "target1":    p.target1,
                    "target2":    p.target2,
                    "sl_pct":     p.sl_pct,
                    "reasoning":  f"Rule-based {p.signal} signal with {p.volume_ratio:.1f}× volume. "
                                  f"SL below support. Target at 1:2 R:R.",
                    "sector":     p.sector,
                    "strength":   p.strength,
                }
                for p in plans[:5]
            ],
            "watchlist":      [],
            "master_insight": "AI analysis unavailable today. Follow rule-engine signals only.",
            "avoid_message":  "Avoid" if ctx.market_type == "HIGH_VOLATILITY" else "",
        }
