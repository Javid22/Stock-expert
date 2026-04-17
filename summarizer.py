"""
AI Summarization module.
Uses the Groq API (LLaMA 3.3 70B) to produce:
  - 5 bullet-point summary
  - Market sentiment (Bullish / Bearish / Neutral)
  - Key market drivers
"""

import time
import json
import logging
from dataclasses import dataclass

import requests

import config

logger = logging.getLogger("stock-bot.summarizer")

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

SYSTEM_PROMPT = """You are a senior financial analyst. You will receive today's stock market news headlines and summaries.

Your job is to produce a concise daily market briefing in the following JSON format (and ONLY this JSON, no markdown fences):

{
  "bullets": [
    "Bullet point 1 – most important market event",
    "Bullet point 2",
    "Bullet point 3",
    "Bullet point 4",
    "Bullet point 5"
  ],
  "sentiment": "Bullish" | "Bearish" | "Neutral",
  "sentiment_reason": "One sentence explaining why",
  "key_drivers": [
    "Driver 1",
    "Driver 2",
    "Driver 3"
  ],
  "market_outlook": "One-paragraph outlook for the next trading session"
}

Rules:
- Be concise and factual.
- Each bullet should be 1-2 sentences max.
- sentiment must be exactly one of: Bullish, Bearish, Neutral.
- key_drivers should be 2-4 items.
- Output valid JSON only. No extra text.
"""


@dataclass
class MarketSummary:
    """Structured output from the AI summarizer."""
    bullets: list[str]
    sentiment: str
    sentiment_reason: str
    key_drivers: list[str]
    market_outlook: str
    raw_json: dict


def _call_groq(news_text: str) -> dict:
    """
    Call the Groq chat completions API with retry logic.
    Returns the parsed JSON dict from the model response.
    """
    headers = {
        "Authorization": f"Bearer {config.GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.GROQ_MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Here are today's stock market news articles:\n\n"
                    f"{news_text}\n\n"
                    f"Please provide the daily market briefing in the JSON format specified."
                ),
            },
        ],
        "temperature": config.GROQ_TEMPERATURE,
        "max_tokens": config.GROQ_MAX_TOKENS,
        "response_format": {"type": "json_object"},
    }

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            logger.info("Calling Groq API (attempt %d)...", attempt)
            resp = requests.post(
                GROQ_API_URL,
                headers=headers,
                json=payload,
                timeout=60,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            logger.info("Groq API responded successfully.")
            return json.loads(content)

        except requests.exceptions.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "?"
            logger.warning(
                "Groq API HTTP error (status %s) on attempt %d: %s",
                status, attempt, exc,
            )
            # Rate limit → wait longer
            if exc.response is not None and exc.response.status_code == 429:
                wait = config.RETRY_DELAY_SECONDS * attempt * 2
                logger.info("Rate limited. Waiting %ds before retry...", wait)
                time.sleep(wait)
            elif attempt < config.MAX_RETRIES:
                time.sleep(config.RETRY_DELAY_SECONDS)

        except (requests.RequestException, json.JSONDecodeError, KeyError) as exc:
            logger.warning("Groq API attempt %d failed: %s", attempt, exc)
            if attempt < config.MAX_RETRIES:
                time.sleep(config.RETRY_DELAY_SECONDS)

    raise RuntimeError("Groq API call failed after all retries.")


def summarize(news_text: str) -> MarketSummary:
    """
    Send news text to Groq LLM and return a structured MarketSummary.
    """
    if not news_text or news_text.startswith("No news"):
        return MarketSummary(
            bullets=["No significant market news was available today."],
            sentiment="Neutral",
            sentiment_reason="No data available for analysis.",
            key_drivers=[],
            market_outlook="Insufficient data to provide an outlook.",
            raw_json={},
        )

    result = _call_groq(news_text)

    return MarketSummary(
        bullets=result.get("bullets", []),
        sentiment=result.get("sentiment", "Neutral"),
        sentiment_reason=result.get("sentiment_reason", ""),
        key_drivers=result.get("key_drivers", []),
        market_outlook=result.get("market_outlook", ""),
        raw_json=result,
    )
