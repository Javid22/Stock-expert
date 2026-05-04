"""
expert_bot.py – Stock Expert Analysis Orchestrator
====================================================
Separate pipeline from the news bot. This one:
  1. Fetches real Nifty 50 stock data (prices, volume, PE, market cap)
  2. Identifies top 5 gainers and top 5 losers
  3. Sends data to Groq AI for expert-level WHY analysis
  4. Formats and sends a rich report to Telegram
"""

import sys
import logging
import traceback

import config
from stock_analyzer import fetch_market_snapshot, format_snapshot_for_llm
from expert_summarizer import analyze_market
from expert_formatter import format_expert_telegram, format_expert_plain
from notifier import send_message, send_plain_fallback
from tracker import log_recommendation, update_daily_prices


def main() -> int:
    """Run the expert analysis pipeline. Returns 0 on success, 1 on failure."""

    logger = config.setup_logging()
    logger.info("=" * 60)
    logger.info("Stock Expert Analysis Bot – Starting")
    logger.info("=" * 60)

    # ---- Step 1: Validate Config ----
    logger.info("[1/5] Validating configuration...")
    errors = config.validate_config()
    if errors:
        for err in errors:
            logger.error("Config error: %s", err)
        logger.critical("Cannot proceed without required configuration. Exiting.")
        return 1
    logger.info("Configuration OK.")

    # ---- Step 2: Fetch Market Data ----
    logger.info("[2/5] Fetching Nifty 50 stock data...")
    try:
        snapshot = fetch_market_snapshot(top_n=5)
        logger.info(
            "Market data ready: %d stocks, %d gainers, %d losers",
            snapshot.total_stocks_analyzed,
            snapshot.market_breadth_positive,
            snapshot.market_breadth_negative,
        )
    except Exception as exc:
        logger.error("Market data fetch failed: %s", exc)
        logger.debug(traceback.format_exc())
        _send_error(logger, "Market data fetch failed", str(exc))
        return 1

    if snapshot.total_stocks_analyzed == 0:
        logger.warning("No stocks fetched. Market may be closed. Sending notice.")
        try:
            send_message(
                "📊 *Stock Expert*\n\nNo market data available today\\. "
                "Markets may be closed or data sources are unreachable\\.",
            )
        except Exception:
            pass
        return 0

    # ---- Step 3: AI Expert Analysis ----
    logger.info("[3/5] Running AI expert analysis...")
    market_text = format_snapshot_for_llm(snapshot)
    logger.debug("Market data for LLM (%d chars):\n%s", len(market_text), market_text[:600])

    try:
        analysis = analyze_market(market_text)
        logger.info("Expert analysis complete. Sentiment: %s", analysis.get("sentiment", "?"))
    except Exception as exc:
        logger.error("AI analysis failed: %s", exc)
        logger.debug(traceback.format_exc())
        _send_error(logger, "AI expert analysis failed", str(exc))
        return 1

    # ---- Step 3b: Track Recommendation in Google Sheets ----
    inv_rec = analysis.get("investment_recommendation", {})
    rec_stock = inv_rec.get("stock", "").strip()
    if rec_stock and rec_stock.upper() not in ("N/A", "", "NONE"):
        logger.info("[3b] Logging recommendation '%s' to Google Sheets...", rec_stock)
        ok = log_recommendation(
            stock_name=rec_stock,
            rationale=inv_rec.get("rationale", ""),
            stop_loss=inv_rec.get("stop_loss", ""),
        )
        if ok:
            logger.info("Updating daily prices for all active recommendations...")
            update_daily_prices()
        else:
            logger.warning("Tracker skipped (non-fatal). Bot will continue.")
    else:
        logger.info("No valid recommendation to track today.")

    # ---- Step 4: Format Report ----
    logger.info("[4/5] Formatting expert report...")
    try:
        telegram_msg = format_expert_telegram(snapshot, analysis)
        plain_msg = format_expert_plain(snapshot, analysis)
        logger.debug("Expert report preview:\n%s", plain_msg[:500])
    except Exception as exc:
        logger.error("Formatting failed: %s", exc)
        return 1

    # ---- Step 5: Send to Telegram ----
    logger.info("[5/5] Sending expert report to Telegram...")
    try:
        send_message(telegram_msg)
        logger.info("✅ Expert report sent successfully!")
    except Exception as exc:
        logger.warning("MarkdownV2 failed (%s). Trying plain text...", exc)
        try:
            send_plain_fallback(plain_msg)
            logger.info("✅ Plain text fallback sent.")
        except Exception as fallback_exc:
            logger.error("Plain text also failed: %s", fallback_exc)
            return 1

    logger.info("=" * 60)
    logger.info("Expert analysis pipeline completed successfully.")
    logger.info("=" * 60)
    return 0


def _send_error(logger: logging.Logger, title: str, detail: str):
    """Attempt to notify Telegram about an error."""
    try:
        msg = (
            f"⚠️ *Stock Expert Error*\n\n"
            f"*{title}*\n"
            f"```\n{detail[:500]}\n```\n\n"
            f"Expert report could not be generated\\."
        )
        send_message(msg)
    except Exception:
        logger.warning("Could not send error notification to Telegram.")


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
