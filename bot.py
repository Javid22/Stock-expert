"""
bot.py – Main Orchestrator
===========================
This is the entry point for the Daily Stock Market Update Bot.
It coordinates all modules in the correct order:
  1. Validate configuration
  2. Fetch news from multiple sources
  3. Summarize using Groq LLM
  4. Format the report
  5. Send via Telegram
"""

import sys
import logging
import traceback

import config
from scraper import fetch_all_news, format_news_for_llm
from summarizer import summarize
from formatter import format_telegram_message, format_plain_text
from notifier import send_message, send_plain_fallback


def main() -> int:
    """Run the full pipeline. Returns 0 on success, 1 on failure."""

    # ---- Step 0: Setup ----
    logger = config.setup_logging()
    logger.info("=" * 60)
    logger.info("Daily Stock Market Update Bot – Starting")
    logger.info("=" * 60)

    # ---- Step 1: Validate Config ----
    logger.info("[1/5] Validating configuration...")
    errors = config.validate_config()
    if errors:
        for err in errors:
            logger.error("Config error: %s", err)
        logger.critical("Cannot proceed without required configuration. Exiting.")
        return 1
    logger.info("Configuration validated successfully.")

    # ---- Step 2: Fetch News ----
    logger.info("[2/5] Fetching stock market news...")
    try:
        news_items = fetch_all_news()
        logger.info("Fetched %d news items.", len(news_items))
    except Exception as exc:
        logger.error("News fetching failed: %s", exc)
        logger.debug(traceback.format_exc())
        # Send error notification to Telegram
        _send_error_notification(logger, "News fetching failed", str(exc))
        return 1

    if not news_items:
        logger.warning("No news items fetched. Sending 'no news' update.")

    # ---- Step 3: Summarize with AI ----
    logger.info("[3/5] Summarizing news with AI (Groq)...")
    news_text = format_news_for_llm(news_items)
    logger.debug("News text for LLM (%d chars):\n%s", len(news_text), news_text[:500])

    try:
        summary = summarize(news_text)
        logger.info("AI summarization complete. Sentiment: %s", summary.sentiment)
    except Exception as exc:
        logger.error("AI summarization failed: %s", exc)
        logger.debug(traceback.format_exc())
        _send_error_notification(logger, "AI summarization failed", str(exc))
        return 1

    # ---- Step 4: Format Report ----
    logger.info("[4/5] Formatting Telegram message...")
    try:
        telegram_msg = format_telegram_message(summary)
        plain_msg = format_plain_text(summary)
        logger.debug("Formatted message preview:\n%s", plain_msg)
    except Exception as exc:
        logger.error("Formatting failed: %s", exc)
        logger.debug(traceback.format_exc())
        return 1

    # ---- Step 5: Send via Telegram ----
    logger.info("[5/5] Sending report to Telegram...")
    try:
        send_message(telegram_msg)
        logger.info("✅ Daily report sent successfully to Telegram!")
    except Exception as exc:
        logger.warning(
            "MarkdownV2 send failed (%s). Trying plain text fallback...", exc
        )
        try:
            send_plain_fallback(plain_msg)
            logger.info("✅ Plain text fallback sent successfully.")
        except Exception as fallback_exc:
            logger.error("Plain text fallback also failed: %s", fallback_exc)
            return 1

    logger.info("=" * 60)
    logger.info("Pipeline completed successfully.")
    logger.info("=" * 60)
    return 0


def _send_error_notification(logger: logging.Logger, title: str, detail: str):
    """Attempt to send an error notification to Telegram."""
    try:
        error_msg = (
            f"⚠️ *Stock Bot Error*\n\n"
            f"*{title}*\n"
            f"```\n{detail[:500]}\n```\n\n"
            f"The daily report could not be generated\\."
        )
        send_message(error_msg)
    except Exception:
        logger.warning("Could not send error notification to Telegram.")


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
