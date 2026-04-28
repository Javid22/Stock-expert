"""
Expert AI Summarizer Module
============================
Uses Groq API with a hedge-fund-analyst persona to explain:
  - WHY top gainers made profit
  - WHY top losers failed expectations
  - Actionable investment insights
"""

import time
import json
import logging

import requests

import config

logger = logging.getLogger("stock-bot.expert-summarizer")

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

EXPERT_SYSTEM_PROMPT = """You are an elite Indian stock market analyst with 20+ years of experience managing institutional portfolios.

You will receive today's market data including:
- Nifty 50 index performance
- Top 5 gainers with their price, volume, sector, PE ratio, market cap
- Top 5 losers with the same metrics

Your job is to produce a DETAILED expert analysis in the following JSON format (and ONLY this JSON, no markdown fences):

{
  "market_overview": "2-3 sentence overview of today's market action",
  "nifty_analysis": "1-2 sentence analysis of Nifty 50 movement and what it signals",
  "top_gainers_analysis": [
    {
      "company": "Company Name",
      "change": "+X.XX%",
      "reason": "Detailed explanation of WHY this stock gained. Include specific catalysts like earnings, sector tailwinds, institutional buying, regulatory changes, or technical breakout.",
      "outlook": "Short-term outlook for this stock"
    }
  ],
  "top_losers_analysis": [
    {
      "company": "Company Name",
      "change": "-X.XX%",
      "reason": "Detailed explanation of WHY this stock lost. Include specific reasons like missed expectations, sector headwinds, profit booking, global cues, or management concerns.",
      "outlook": "Short-term outlook for this stock"
    }
  ],
  "sector_insight": "Which sectors are showing strength and which are weak, and why",
  "money_making_tip": "One specific, actionable insight for retail investors based on today's data. Be specific - mention a sector, theme, or approach.",
  "investment_recommendation": {
    "stock": "Specific company name expected to rise",
    "rationale": "Why this stock is expected to rise based on today's data",
    "stop_loss": "Suggested stop loss level/percentage and how long to keep it"
  },
  "risk_warning": "One key risk that investors should watch out for tomorrow/this week",
  "sentiment": "Bullish" | "Bearish" | "Neutral"
}

Rules:
- Be specific and factual. No generic advice like 'do your own research'.
- For each company, explain the REAL reason behind the move using your financial expertise.
- Consider PE ratios, volume patterns, sector trends, and macro factors.
- The money_making_tip should be genuinely insightful, not generic.
- Output valid JSON only. No extra text.
"""


def _call_groq(market_data_text: str) -> dict:
    """Call the Groq API with expert analysis prompt."""
    headers = {
        "Authorization": f"Bearer {config.GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.GROQ_MODEL,
        "messages": [
            {"role": "system", "content": EXPERT_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Here is today's Indian stock market data (Nifty 50):\n\n"
                    f"{market_data_text}\n\n"
                    f"Provide your expert analysis in the JSON format specified. "
                    f"Explain the real reasons behind each stock's movement."
                ),
            },
        ],
        "temperature": config.GROQ_TEMPERATURE,
        "max_tokens": config.GROQ_MAX_TOKENS,
        "response_format": {"type": "json_object"},
    }

    for attempt in range(1, config.MAX_RETRIES + 1):
        try:
            logger.info("Calling Groq API for expert analysis (attempt %d)...", attempt)
            resp = requests.post(
                GROQ_API_URL,
                headers=headers,
                json=payload,
                timeout=60,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            logger.info("Groq expert analysis received successfully.")
            return json.loads(content)

        except requests.exceptions.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "?"
            logger.warning("Groq API HTTP %s on attempt %d: %s", status, attempt, exc)
            if exc.response is not None and exc.response.status_code == 429:
                wait = config.RETRY_DELAY_SECONDS * attempt * 2
                logger.info("Rate limited. Waiting %ds...", wait)
                time.sleep(wait)
            elif attempt < config.MAX_RETRIES:
                time.sleep(config.RETRY_DELAY_SECONDS)

        except (requests.RequestException, json.JSONDecodeError, KeyError) as exc:
            logger.warning("Groq API attempt %d failed: %s", attempt, exc)
            if attempt < config.MAX_RETRIES:
                time.sleep(config.RETRY_DELAY_SECONDS)

    raise RuntimeError("Groq expert analysis failed after all retries.")


def analyze_market(market_data_text: str) -> dict:
    """
    Send market data to Groq and return expert analysis dict.
    """
    if not market_data_text or "No" in market_data_text[:20]:
        return {
            "market_overview": "Markets were closed or no data was available today.",
            "top_gainers_analysis": [],
            "top_losers_analysis": [],
            "sentiment": "Neutral",
            "money_making_tip": "No actionable insights today.",
            "investment_recommendation": {
                "stock": "N/A",
                "rationale": "Market closed or no data available.",
                "stop_loss": "N/A"
            }
        }

    return _call_groq(market_data_text)
