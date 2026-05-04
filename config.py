"""
Configuration module for the Daily Stock Market Update Bot.
Loads all environment variables and provides centralized config access.
"""

import os
import logging

# --- API Keys (loaded from environment / GitHub Secrets) ---
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

# --- Google Sheets Tracker (optional but recommended) ---
# Set GOOGLE_SERVICE_ACCOUNT_JSON to the full JSON string of your service account key
# (raw JSON or base64-encoded). Share your Google Sheet with the service account email.
GOOGLE_SERVICE_ACCOUNT_JSON = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "")

GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_MAX_TOKENS = int(os.environ.get("GROQ_MAX_TOKENS", "2048"))
GROQ_TEMPERATURE = float(os.environ.get("GROQ_TEMPERATURE", "0.4"))

# --- Scraper Settings ---
MAX_HEADLINES = int(os.environ.get("MAX_HEADLINES", "20"))
REQUEST_TIMEOUT = int(os.environ.get("REQUEST_TIMEOUT", "15"))

# --- Retry Settings ---
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "3"))
RETRY_DELAY_SECONDS = int(os.environ.get("RETRY_DELAY_SECONDS", "5"))

# --- Logging ---
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-18s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging() -> logging.Logger:
    """Configure and return the root logger for the application."""
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL, logging.INFO),
        format=LOG_FORMAT,
        datefmt=LOG_DATE_FORMAT,
    )
    logger = logging.getLogger("stock-bot")
    logger.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
    return logger


def validate_config() -> list[str]:
    """
    Validate that all required configuration values are set.
    Returns a list of missing config keys (empty list = all good).
    """
    errors: list[str] = []
    if not GROQ_API_KEY:
        errors.append("GROQ_API_KEY is not set")
    if not TELEGRAM_BOT_TOKEN:
        errors.append("TELEGRAM_BOT_TOKEN is not set")
    if not TELEGRAM_CHAT_ID:
        errors.append("TELEGRAM_CHAT_ID is not set")
    return errors
