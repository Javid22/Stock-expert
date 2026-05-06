"""
intraday_bot.py – Main Intraday Expert Pipeline Orchestrator
=============================================================
6-Layer Expert Workflow:

  Layer 1: market_context     → What kind of day is this?
  Layer 2: stock_scanner      → Which stocks have opportunity?
  Layer 3: level_calculator   → Where are the key price levels?
  Layer 4: signal_engine      → Does the move have confirmation? (Rules 70%)
  Layer 5: intraday_analyzer  → AI validation + ranking + confidence (AI 30%)
  Layer 6: risk_engine        → Entry / SL / Target / Position Size

Output → Telegram message (daily) with:
  ✅ Risk day warning (if applicable)
  ✅ Market context
  ✅ Top 3–5 intraday trade plans (Entry/SL/T1/T2/R:R)
  ✅ Watchlist
  ✅ Master daily insight
"""

import sys
import logging
import traceback

import config
from market_context import fetch_market_context
from stock_scanner import scan_stocks
from level_calculator import calculate_all_levels
from signal_engine import generate_signals, Signal
from risk_engine import build_trade_plans
from intraday_analyzer import run_intraday_ai
from intraday_formatter import format_intraday_telegram, format_intraday_plain
from notifier import send_message, send_plain_fallback


def main() -> int:
    """Run the full 6-layer intraday expert pipeline. Returns 0 on success."""

    logger = config.setup_logging()
    logger.info("=" * 65)
    logger.info("  INTRADAY EXPERT BOT — Starting Pipeline")
    logger.info("=" * 65)

    # ── Config Validation ────────────────────────────────────────────────────
    logger.info("[0/6] Validating configuration...")
    errors = config.validate_config()
    if errors:
        for err in errors:
            logger.error("Config error: %s", err)
        logger.critical("Missing required config. Exiting.")
        return 1
    logger.info("Config OK.")

    # ── Layer 1: Market Context ───────────────────────────────────────────────
    logger.info("[1/6] LAYER 1 — Market Context Engine...")
    try:
        ctx = fetch_market_context()
        logger.info(
            "Context: %s | Risk: %s | VIX: %.1f | Nifty: %+.2f%% | BankNifty: %+.2f%%",
            ctx.market_type, ctx.day_risk, ctx.india_vix,
            ctx.nifty_change_pct, ctx.bank_nifty_change_pct,
        )
    except Exception as exc:
        logger.error("Layer 1 failed: %s", exc)
        logger.debug(traceback.format_exc())
        _notify_error(logger, "Market Context failed", str(exc))
        return 1

    # If market data is completely unavailable (likely market closed / holiday)
    if ctx.nifty_value == 0.0:
        logger.warning("Nifty data unavailable — market may be closed. Sending notice.")
        try:
            send_message(
                "📊 *Intraday Expert*\n\n"
                "No market data available\\. Markets may be closed today\\.",
            )
        except Exception:
            pass
        return 0

    # ── Layer 2: Stock Scanner ────────────────────────────────────────────────
    logger.info("[2/6] LAYER 2 — Stock Scanner (volume + momentum filter)...")
    try:
        scanned = scan_stocks(top_n=15)
        logger.info("Scanner returned %d candidates.", len(scanned))
    except Exception as exc:
        logger.error("Layer 2 failed: %s", exc)
        scanned = []

    if not scanned:
        logger.warning("No stocks passed scanner filters. Sending minimal report.")
        _send_no_setups(logger, ctx)
        return 0

    # ── Layer 3: Level Calculator ─────────────────────────────────────────────
    logger.info("[3/6] LAYER 3 — Key Level Calculator (pivot / S&R)...")
    try:
        levels = calculate_all_levels(scanned)
        logger.info("Levels calculated for %d stocks.", len(levels))
    except Exception as exc:
        logger.error("Layer 3 failed: %s", exc)
        logger.debug(traceback.format_exc())
        levels = []

    # ── Layer 4: Signal Engine ────────────────────────────────────────────────
    logger.info("[4/6] LAYER 4 — Signal Engine (rules 70%%)...")
    try:
        signals = generate_signals(levels, scanned, ctx)
        actionable = [s for s in signals if s.signal != Signal.WAIT]
        watchlist  = [s for s in signals if s.signal == Signal.WAIT]
        logger.info(
            "Signals: %d actionable (BUY/SELL), %d watchlist",
            len(actionable), len(watchlist),
        )
    except Exception as exc:
        logger.error("Layer 4 failed: %s", exc)
        actionable, watchlist = [], []

    # ── Layer 6: Risk Engine (runs before AI so AI gets full plans) ──────────
    logger.info("[5/6] LAYER 6 — Risk Engine (Entry / SL / Target)...")
    try:
        trade_plans = build_trade_plans(actionable)
        logger.info("Trade plans built: %d valid plans.", len(trade_plans))
    except Exception as exc:
        logger.error("Layer 6 failed: %s", exc)
        trade_plans = []

    # ── Layer 5: AI Analysis ──────────────────────────────────────────────────
    logger.info("[6/6] LAYER 5 — AI Decision Layer (Groq 30%%)...")
    try:
        ai_result = run_intraday_ai(ctx, trade_plans, watchlist)
        logger.info(
            "AI result: day_type=%s | risk_day=%s | top_trades=%d",
            ai_result.get("day_type", "?"),
            ai_result.get("is_risk_day", False),
            len(ai_result.get("top_trades", [])),
        )
    except Exception as exc:
        logger.error("Layer 5 AI failed: %s", exc)
        logger.debug(traceback.format_exc())
        # Build fallback AI result from rule-engine output
        ai_result = _fallback_ai_result(ctx, trade_plans)

    # ── Format & Send ─────────────────────────────────────────────────────────
    logger.info("Formatting and sending Telegram message...")
    try:
        telegram_msg = format_intraday_telegram(ctx, ai_result)
        plain_msg    = format_intraday_plain(ctx, ai_result)
    except Exception as exc:
        logger.error("Formatting failed: %s", exc)
        return 1

    try:
        send_message(telegram_msg)
        logger.info("✅ Intraday expert report sent successfully!")
    except Exception as exc:
        logger.warning("MarkdownV2 send failed (%s). Trying plain text...", exc)
        try:
            send_plain_fallback(plain_msg)
            logger.info("✅ Plain text fallback sent.")
        except Exception as fallback_exc:
            logger.error("Plain text also failed: %s", fallback_exc)
            return 1

    logger.info("=" * 65)
    logger.info("  Intraday expert pipeline completed successfully.")
    logger.info("=" * 65)
    return 0


# ── Helpers ────────────────────────────────────────────────────────────────────

def _notify_error(logger: logging.Logger, title: str, detail: str):
    try:
        send_message(
            f"⚠️ *Intraday Expert Error*\n\n*{title}*\n"
            f"```\n{detail[:400]}\n```\n"
            "Report could not be generated\\."
        )
    except Exception:
        logger.warning("Could not send error notification.")


def _send_no_setups(logger: logging.Logger, ctx):
    try:
        market_type_clean = ctx.market_type.replace("_", " ")
        lines = [
            "📊 *INTRADAY EXPERT REPORT*",
            "",
            "ℹ️ *No qualifying setups today\\.*",
            f"Market: {market_type_clean}",
            f"Nifty: {ctx.nifty_change_pct:+.2f}%  VIX: {ctx.india_vix}",
            "",
            "_No stocks met all scanner criteria\\. Sit out\\._",
            "",
            "🤖 _AI Intraday Expert \\| NOT financial advice_",
        ]
        send_message("\n".join(lines))
    except Exception as exc:
        logger.warning("Could not send no-setup notice: %s", exc)


def _fallback_ai_result(ctx, plans) -> dict:
    return {
        "day_type":      ctx.market_type,
        "day_summary":   (
            f"Nifty {ctx.nifty_change_pct:+.2f}%, Bank Nifty {ctx.bank_nifty_change_pct:+.2f}%. "
            f"VIX at {ctx.india_vix}. Strategy: {ctx.strategy}."
        ),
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
                "reasoning":  (
                    f"Rule-based {p.signal} on {p.company_name}. "
                    f"Volume spike {p.volume_ratio:.1f}× confirms momentum."
                ),
                "sector":     p.sector,
                "strength":   p.strength,
            }
            for p in plans[:5]
        ],
        "watchlist":      [],
        "master_insight": "AI unavailable. Follow rule-engine signals with strict SL discipline.",
        "avoid_message":  "Avoid trading" if ctx.market_type == "HIGH_VOLATILITY" else "",
    }


if __name__ == "__main__":
    sys.exit(main())
