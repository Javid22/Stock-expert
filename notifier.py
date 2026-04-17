"""
Telegram notification module.
Sends the formatted daily report to a Telegram chat via the Bot API.
"""

import time
import logging

import requests

import config

logger = logging.getLogger("stock-bot.notifier")

TELEGRAM_API_BASE = "https://api.telegram.org/bot{token}"


def _send_request(method: str, payload: dict) -> dict:
    """Send a request to the Telegram Bot API with retries."""
    url = f"{TELEGRAM_API_BASE.format(token=config.TELEGRAM_BOT_TOKEN)}/{method}"

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            logger.info("Telegram API call: %s (attempt %d)", method, attempt)
            resp = requests.post(url, json=payload, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            if data.get("ok"):
                logger.info("Telegram API call succeeded.")
                return data
            else:
                logger.warning(
                    "Telegram API returned ok=false: %s", data.get("description", "")
                )
        except requests.RequestException as exc:
            logger.warning("Telegram API attempt %d failed: %s", attempt, exc)

        if attempt < config.MAX_RETRIES:
            time.sleep(config.RETRY_DELAY_SECONDS)

    raise RuntimeError(f"Telegram API call '{method}' failed after {config.MAX_RETRIES} retries.")


def send_message(text: str, parse_mode: str = "MarkdownV2") -> dict:
    """
    Send a text message to the configured Telegram chat.

    Args:
        text: The message content.
        parse_mode: Telegram parse mode (MarkdownV2, HTML, or empty for plain).

    Returns:
        The Telegram API response dict.
    """
    payload: dict = {
        "chat_id": config.TELEGRAM_CHAT_ID,
        "text": text,
        "disable_web_page_preview": True,
    }
    if parse_mode:
        payload["parse_mode"] = parse_mode

    # Telegram messages have a 4096 character limit.
    # If the message is too long, split and send in chunks.
    if len(text) <= 4096:
        return _send_request("sendMessage", payload)

    logger.warning("Message too long (%d chars). Splitting into chunks.", len(text))
    return _send_chunked(text, parse_mode)


def _send_chunked(text: str, parse_mode: str) -> dict:
    """Split a long message into <=4096-char chunks and send each."""
    chunks: list[str] = []
    while text:
        if len(text) <= 4096:
            chunks.append(text)
            break
        # Find a good split point (newline near the limit)
        split_at = text.rfind("\n", 0, 4096)
        if split_at == -1:
            split_at = 4096
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip("\n")

    last_response = {}
    for i, chunk in enumerate(chunks, 1):
        logger.info("Sending chunk %d/%d (%d chars)", i, len(chunks), len(chunk))
        payload = {
            "chat_id": config.TELEGRAM_CHAT_ID,
            "text": chunk,
            "disable_web_page_preview": True,
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode
        last_response = _send_request("sendMessage", payload)
        if i < len(chunks):
            time.sleep(1)  # Avoid Telegram rate limits

    return last_response


def send_plain_fallback(text: str) -> dict:
    """Send a plain-text message (no formatting) as fallback."""
    return send_message(text, parse_mode="")
