"""
stock_scanner.py – Layer 2: Intraday Stock Scanner
====================================================
Scans a broad Nifty universe and returns a shortlist of
high-momentum, high-volume stocks suitable for intraday trading.

Filters applied (in order):
  1. Volume > 1.5× 30-day average  (volume spike)
  2. |price change| ≥ 1.0%          (momentum)
  3. Liquidity proxy: volume × price ≥ ₹5 Cr
  4. Top 10 by composite score
"""

import time
import logging
from dataclasses import dataclass, field

import yfinance as yf

logger = logging.getLogger("stock-bot.scanner")

# ── Universe: Nifty 100 representative set (NSE tickers) ─────────────────────
SCAN_UNIVERSE: dict[str, str] = {
    # Nifty 50 core
    "RELIANCE.NS":   "Reliance Industries",
    "TCS.NS":        "TCS",
    "HDFCBANK.NS":   "HDFC Bank",
    "INFY.NS":       "Infosys",
    "ICICIBANK.NS":  "ICICI Bank",
    "HINDUNILVR.NS": "HUL",
    "ITC.NS":        "ITC",
    "SBIN.NS":       "SBI",
    "BHARTIARTL.NS": "Airtel",
    "BAJFINANCE.NS": "Bajaj Finance",
    "KOTAKBANK.NS":  "Kotak Bank",
    "LT.NS":         "L&T",
    "HCLTECH.NS":    "HCL Tech",
    "AXISBANK.NS":   "Axis Bank",
    "MARUTI.NS":     "Maruti",
    "SUNPHARMA.NS":  "Sun Pharma",
    "TITAN.NS":      "Titan",
    "BAJAJFINSV.NS": "Bajaj Finserv",
    "WIPRO.NS":      "Wipro",
    "ONGC.NS":       "ONGC",
    "NTPC.NS":       "NTPC",
    "TATAMOTORS.NS": "Tata Motors",
    "JSWSTEEL.NS":   "JSW Steel",
    "POWERGRID.NS":  "Power Grid",
    "M&M.NS":        "M&M",
    "TATASTEEL.NS":  "Tata Steel",
    "ADANIENT.NS":   "Adani Enterprises",
    "ADANIPORTS.NS": "Adani Ports",
    "COALINDIA.NS":  "Coal India",
    "TECHM.NS":      "Tech Mahindra",
    "HINDALCO.NS":   "Hindalco",
    "INDUSINDBK.NS": "IndusInd Bank",
    "SBILIFE.NS":    "SBI Life",
    "BRITANNIA.NS":  "Britannia",
    "NESTLEIND.NS":  "Nestle India",
    "DIVISLAB.NS":   "Divis Labs",
    "GRASIM.NS":     "Grasim",
    "CIPLA.NS":      "Cipla",
    "DRREDDY.NS":    "Dr. Reddy's",
    "EICHERMOT.NS":  "Eicher Motors",
    "APOLLOHOSP.NS": "Apollo Hospitals",
    "HEROMOTOCO.NS": "Hero MotoCorp",
    "BPCL.NS":       "BPCL",
    "TATACONSUM.NS": "Tata Consumer",
    "HDFCLIFE.NS":   "HDFC Life",
    "BAJAJ-AUTO.NS": "Bajaj Auto",
    "UPL.NS":        "UPL",
    # Mid-cap additions for broader scanning
    "PIDILITIND.NS": "Pidilite",
    "HAVELLS.NS":    "Havells",
    "SIEMENS.NS":    "Siemens India",
    "DMART.NS":      "DMart",
    "MOTHERSON.NS":  "Motherson",
    "TRENT.NS":      "Trent",
    "ZOMATO.NS":     "Zomato",
    "PAYTM.NS":      "Paytm",
    "NYKAA.NS":      "Nykaa",
    "POLICYBZR.NS":  "PolicyBazaar",
    "CANBK.NS":      "Canara Bank",
    "PNB.NS":        "PNB",
    "BANKBARODA.NS": "Bank of Baroda",
    "IDEA.NS":       "Vodafone Idea",
    "TATAPOWER.NS":  "Tata Power",
    "IRFC.NS":       "IRFC",
    "RECLTD.NS":     "REC",
    "PFC.NS":        "PFC",
    "NHPC.NS":       "NHPC",
}

# ── Scan thresholds ────────────────────────────────────────────────────────────
MIN_VOLUME_RATIO   = 1.5    # Current volume must be ≥ 1.5× avg volume
MIN_PRICE_CHANGE   = 1.0    # Minimum absolute % change
MIN_LIQUIDITY_CR   = 5      # Minimum ₹5 Crore traded today


@dataclass
class ScannedStock:
    ticker: str
    company_name: str
    current_price: float
    prev_close: float
    change_pct: float
    volume: int
    avg_volume: int
    volume_ratio: float          # current_vol / avg_vol
    liquidity_cr: float          # ₹ crore traded today
    day_high: float
    day_low: float
    fifty_two_week_high: float
    fifty_two_week_low: float
    sector: str
    composite_score: float       # Higher = stronger opportunity


def _score(stock: ScannedStock) -> float:
    """Composite momentum-volume score for ranking."""
    return abs(stock.change_pct) * stock.volume_ratio


def _fetch_one(ticker: str, name: str) -> "ScannedStock | None":
    try:
        t    = yf.Ticker(ticker)
        info = t.info

        current  = float(info.get("regularMarketPrice") or info.get("currentPrice") or 0)
        prev     = float(info.get("regularMarketPreviousClose") or info.get("previousClose") or 0)
        volume   = int(info.get("volume") or info.get("regularMarketVolume") or 0)
        avg_vol  = int(info.get("averageVolume") or info.get("averageVolume10days") or 1)
        day_high = float(info.get("dayHigh") or info.get("regularMarketDayHigh") or 0)
        day_low  = float(info.get("dayLow")  or info.get("regularMarketDayLow")  or 0)
        wk52h    = float(info.get("fiftyTwoWeekHigh") or 0)
        wk52l    = float(info.get("fiftyTwoWeekLow")  or 0)
        sector   = info.get("sector", "Unknown")

        if not current or not prev:
            return None

        change_pct  = round(((current - prev) / prev) * 100, 2)
        vol_ratio   = round(volume / avg_vol, 2) if avg_vol else 0
        liq_cr      = round((volume * current) / 1e7, 2)   # ₹ crore

        stock = ScannedStock(
            ticker=ticker,
            company_name=name,
            current_price=round(current, 2),
            prev_close=round(prev, 2),
            change_pct=change_pct,
            volume=volume,
            avg_volume=avg_vol,
            volume_ratio=vol_ratio,
            liquidity_cr=liq_cr,
            day_high=round(day_high, 2),
            day_low=round(day_low, 2),
            fifty_two_week_high=round(wk52h, 2),
            fifty_two_week_low=round(wk52l, 2),
            sector=sector,
            composite_score=0.0,
        )
        stock.composite_score = round(_score(stock), 2)
        return stock

    except Exception as exc:
        logger.warning("Scanner skip %s: %s", ticker, exc)
        return None


def scan_stocks(top_n: int = 10) -> list[ScannedStock]:
    """
    Scan the universe and return the top_n intraday candidates.
    Applies volume spike + momentum + liquidity filters.
    """
    logger.info("Scanning %d stocks for intraday opportunities...", len(SCAN_UNIVERSE))

    candidates: list[ScannedStock] = []

    for ticker, name in SCAN_UNIVERSE.items():
        stock = _fetch_one(ticker, name)
        time.sleep(0.2)

        if stock is None:
            continue

        # --- Filter gates ---
        if abs(stock.change_pct) < MIN_PRICE_CHANGE:
            continue
        if stock.volume_ratio < MIN_VOLUME_RATIO:
            continue
        if stock.liquidity_cr < MIN_LIQUIDITY_CR:
            continue

        candidates.append(stock)

    # Sort by composite score descending
    candidates.sort(key=lambda s: s.composite_score, reverse=True)
    result = candidates[:top_n]

    logger.info(
        "Scanner: %d candidates after filters → returning top %d",
        len(candidates), len(result),
    )
    return result
