"""
tracker.py – Google Sheets Stock Recommendation Tracker
=========================================================
Every time the expert bot recommends a "Top Stock to Buy", this module:
  1. Looks up (or creates) a Google Sheet in your Drive called "Stock Tracker"
  2. Logs a new recommendation row on the "Recommendations" sheet
  3. Updates daily closing prices + % change (vs recommendation day price)
     for ALL previously recommended stocks that are still "Active"

Sheet Structure
---------------
Sheet 1 – "Recommendations"
  Date Recommended | Stock Name | Ticker Symbol | Price at Recommendation |
  Stop-Loss | Rationale | Status (Active/Closed)

Sheet 2 – "Daily Price Log"
  Date | Stock Name | Ticker Symbol | Today's Price |
  Change vs Rec Price (₹) | Change vs Rec Price (%) | Change vs Yesterday (%)

Google Sheets Auth
------------------
Uses a Service Account JSON key stored as the environment variable
GOOGLE_SERVICE_ACCOUNT_JSON (the full JSON string, base64 or raw).
Share your Google Sheet with the service account email to grant write access.
"""

import json
import logging
import os
import base64
import traceback
from datetime import datetime, timezone, timedelta

import yfinance as yf
import config

logger = logging.getLogger("stock-bot.tracker")

# ---- Constants ----
SPREADSHEET_TITLE = "Stock Expert Tracker"
REC_SHEET = "Recommendations"
LOG_SHEET = "Daily Price Log"
IST = timezone(timedelta(hours=5, minutes=30))


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_ist_today() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def _get_ist_now_str() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %I:%M %p IST")


def _get_credentials():
    """
    Build a gspread-compatible ServiceAccountCredentials object.
    Reads from env var GOOGLE_SERVICE_ACCOUNT_JSON.
    The value can be:
      - a raw JSON string, OR
      - a base64-encoded JSON string (useful for GitHub Secrets)
    """
    import gspread
    from google.oauth2.service_account import Credentials

    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    # raw = config.GOOGLE_SERVICE_ACCOUNT_JSON
    if not raw:
        raise EnvironmentError(
            "GOOGLE_SERVICE_ACCOUNT_JSON environment variable is not set."
        )

    # Try base64-decode first; fall back to treating as raw JSON
    try:
        decoded = base64.b64decode(raw).decode("utf-8")
        sa_info = json.loads(decoded)
    except Exception:
        sa_info = json.loads(raw)

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_info(sa_info, scopes=scopes)
    gc = gspread.authorize(creds)
    return gc


def _open_or_create_spreadsheet(gc):
    """
    Open the tracker spreadsheet.
    NOTE: You must manually create a sheet named 'Stock Expert Tracker'
    in your Google Drive and share it with the service account email
    as 'Editor' to avoid storage quota errors.
    """
    import gspread

    try:
        sh = gc.open(SPREADSHEET_TITLE)
        logger.info("✅ Successfully connected to existing spreadsheet: %s", SPREADSHEET_TITLE)
        return sh
    except gspread.SpreadsheetNotFound:
        logger.error(
            "❌ Spreadsheet '%s' not found! Please create it manually in your Google Drive "
            "and share it with: %s",
            SPREADSHEET_TITLE, "kanguva@natural-treat-489207-r4.iam.gserviceaccount.com"
        )
        raise RuntimeError(f"Spreadsheet '{SPREADSHEET_TITLE}' not found or not shared.")


def _ensure_sheet(sh, title: str, headers: list[str]):
    """Return a worksheet with the given title, creating it with headers if needed."""
    import gspread

    try:
        ws = sh.worksheet(title)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=title, rows=1000, cols=len(headers) + 2)
        ws.append_row(headers, value_input_option="USER_ENTERED")
        # Bold the header row
        ws.format("1", {"textFormat": {"bold": True}})
        logger.info("Created worksheet: %s", title)
    return ws


def _get_current_price(ticker: str) -> float | None:
    """Fetch the latest closing price for a ticker via yfinance."""
    try:
        t = yf.Ticker(ticker)
        info = t.info
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        if price:
            return round(float(price), 2)
    except Exception as exc:
        logger.warning("Could not fetch price for %s: %s", ticker, exc)
    return None


def _resolve_ticker(stock_name: str) -> str:
    """
    Try to map a plain company name returned by the LLM to a .NS ticker.
    Uses a simple lookup against the Nifty 50 ticker dict from stock_analyzer.
    Falls back to 'UNKNOWN.NS' if not found.
    """
    from stock_analyzer import NIFTY_50_TICKERS

    name_lower = stock_name.lower().strip()
    # First: exact match on company name
    for ticker, name in NIFTY_50_TICKERS.items():
        if name.lower() == name_lower:
            return ticker

    # Second: partial match (e.g. "Infosys" matches "Infosys Limited")
    for ticker, name in NIFTY_50_TICKERS.items():
        if name_lower in name.lower() or name.lower() in name_lower:
            return ticker

    # Third: check if the LLM already returned a ticker-like string
    if "." in stock_name:
        return stock_name.upper()

    # Final fallback: append .NS and hope for the best
    candidate = stock_name.upper().replace(" ", "") + ".NS"
    logger.warning("Could not resolve ticker for '%s', guessing: %s", stock_name, candidate)
    return candidate


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def log_recommendation(stock_name: str, rationale: str, stop_loss: str) -> bool:
    """
    Log a new 'Top Stock to Buy' recommendation into the Recommendations sheet.
    Also fetches and records the current price at the time of recommendation.

    Returns True on success, False on failure (non-fatal – bot continues).
    """
    try:
        gc = _get_credentials()
        sh = _open_or_create_spreadsheet(gc)

        rec_ws = _ensure_sheet(sh, REC_SHEET, [
            "Date Recommended",
            "Stock Name",
            "Ticker",
            "Price at Recommendation (₹)",
            "Stop-Loss",
            "Rationale",
            "Status",
        ])

        ticker = _resolve_ticker(stock_name)
        price = _get_current_price(ticker)
        price_str = str(price) if price is not None else "N/A"

        today = _get_ist_today()

        # Check if we already logged this stock today (avoid duplicates on re-runs)
        existing = rec_ws.get_all_records()
        for row in existing:
            if str(row.get("Date Recommended")) == today and \
               str(row.get("Stock Name", "")).lower() == stock_name.lower():
                logger.info(
                    "Recommendation for '%s' on %s already logged. Skipping.", stock_name, today
                )
                return True

        rec_ws.append_row(
            [today, stock_name, ticker, price_str, stop_loss, rationale, "Active"],
            value_input_option="USER_ENTERED",
        )
        logger.info(
            "✅ Logged recommendation: %s | %s | ₹%s", stock_name, ticker, price_str
        )
        return True

    except Exception as exc:
        logger.error("Tracker log_recommendation failed: %s", exc)
        logger.debug(traceback.format_exc())
        return False


def update_daily_prices() -> bool:
    """
    For every 'Active' recommendation in the Recommendations sheet,
    fetch today's price and append a row to the Daily Price Log with:
      - Today's price
      - Change in ₹ vs recommendation day price
      - Change in % vs recommendation day price
      - Change in % vs yesterday's logged price

    Returns True on success, False on failure (non-fatal).
    """
    try:
        gc = _get_credentials()
        sh = _open_or_create_spreadsheet(gc)

        rec_ws = _ensure_sheet(sh, REC_SHEET, [
            "Date Recommended", "Stock Name", "Ticker",
            "Price at Recommendation (₹)", "Stop-Loss", "Rationale", "Status",
        ])
        log_ws = _ensure_sheet(sh, LOG_SHEET, [
            "Date",
            "Stock Name",
            "Ticker",
            "Today's Price (₹)",
            "Change vs Rec Price (₹)",
            "Change vs Rec Price (%)",
            "Change vs Yesterday (%)",
        ])

        recommendations = rec_ws.get_all_records()
        existing_logs = log_ws.get_all_records()
        today = _get_ist_today()
        rows_added = 0

        for rec in recommendations:
            status = str(rec.get("Status", "")).strip().lower()
            if status != "active":
                continue

            stock_name = str(rec.get("Stock Name", "")).strip()
            ticker = str(rec.get("Ticker", "")).strip()
            rec_price_raw = rec.get("Price at Recommendation (₹)", "")

            try:
                rec_price = float(str(rec_price_raw).replace("₹", "").strip())
            except (ValueError, TypeError):
                logger.warning("Invalid rec price for %s: '%s'. Skipping.", stock_name, rec_price_raw)
                continue

            # Skip if already logged today
            already_logged = any(
                str(r.get("Date")) == today and
                str(r.get("Ticker", "")).upper() == ticker.upper()
                for r in existing_logs
            )
            if already_logged:
                logger.info("Price for %s already logged today. Skipping.", stock_name)
                continue

            # Fetch today's price
            current_price = _get_current_price(ticker)
            if current_price is None:
                logger.warning("Could not get price for %s (%s). Skipping.", stock_name, ticker)
                continue

            # Change vs recommendation price
            change_rs = round(current_price - rec_price, 2)
            change_pct_vs_rec = round((change_rs / rec_price) * 100, 2) if rec_price else 0.0

            # Change vs yesterday (find last log entry for this ticker)
            past_prices = sorted(
                [r for r in existing_logs if str(r.get("Ticker", "")).upper() == ticker.upper()],
                key=lambda r: str(r.get("Date", "")),
                reverse=True,
            )
            if past_prices:
                try:
                    yesterday_price = float(
                        str(past_prices[0].get("Today's Price (₹)", "0")).replace("₹", "").strip()
                    )
                    change_vs_yesterday = round(
                        ((current_price - yesterday_price) / yesterday_price) * 100
                        if yesterday_price else 0.0,
                        2,
                    )
                except (ValueError, TypeError):
                    change_vs_yesterday = 0.0
            else:
                change_vs_yesterday = 0.0  # First day — no prior entry

            log_ws.append_row(
                [
                    today,
                    stock_name,
                    ticker,
                    current_price,
                    change_rs,
                    change_pct_vs_rec,
                    change_vs_yesterday,
                ],
                value_input_option="USER_ENTERED",
            )
            rows_added += 1
            logger.info(
                "📊 Price logged: %s | ₹%s | vs rec: %+.2f%% | vs yesterday: %+.2f%%",
                stock_name, current_price, change_pct_vs_rec, change_vs_yesterday,
            )

        logger.info("✅ Daily price update complete. %d rows added.", rows_added)
        return True

    except Exception as exc:
        logger.error("Tracker update_daily_prices failed: %s", exc)
        logger.debug(traceback.format_exc())
        return False
