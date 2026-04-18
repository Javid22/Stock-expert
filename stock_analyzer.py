"""
Stock Analyzer Module
=====================
Fetches real-time stock data for Nifty 50 companies using yfinance.
Identifies top gainers, top losers, and collects key metrics.
"""

import time
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta

import yfinance as yf

import config

logger = logging.getLogger("stock-bot.analyzer")

# --- Nifty 50 Tickers (NSE format for yfinance) ---
NIFTY_50_TICKERS: dict[str, str] = {
    "RELIANCE.NS": "Reliance Industries",
    "TCS.NS": "Tata Consultancy Services",
    "HDFCBANK.NS": "HDFC Bank",
    "INFY.NS": "Infosys",
    "ICICIBANK.NS": "ICICI Bank",
    "HINDUNILVR.NS": "Hindustan Unilever",
    "ITC.NS": "ITC Limited",
    "SBIN.NS": "State Bank of India",
    "BHARTIARTL.NS": "Bharti Airtel",
    "BAJFINANCE.NS": "Bajaj Finance",
    "KOTAKBANK.NS": "Kotak Mahindra Bank",
    "LT.NS": "Larsen & Toubro",
    "HCLTECH.NS": "HCL Technologies",
    "AXISBANK.NS": "Axis Bank",
    "ASIANPAINT.NS": "Asian Paints",
    "MARUTI.NS": "Maruti Suzuki",
    "SUNPHARMA.NS": "Sun Pharma",
    "TITAN.NS": "Titan Company",
    "ULTRACEMCO.NS": "UltraTech Cement",
    "BAJAJFINSV.NS": "Bajaj Finserv",
    "WIPRO.NS": "Wipro",
    "ONGC.NS": "ONGC",
    "NTPC.NS": "NTPC Limited",
    "TATAMOTORS.NS": "Tata Motors",
    "JSWSTEEL.NS": "JSW Steel",
    "POWERGRID.NS": "Power Grid Corp",
    "M&M.NS": "Mahindra & Mahindra",
    "TATASTEEL.NS": "Tata Steel",
    "ADANIENT.NS": "Adani Enterprises",
    "ADANIPORTS.NS": "Adani Ports",
    "COALINDIA.NS": "Coal India",
    "TECHM.NS": "Tech Mahindra",
    "HINDALCO.NS": "Hindalco Industries",
    "INDUSINDBK.NS": "IndusInd Bank",
    "SBILIFE.NS": "SBI Life Insurance",
    "BRITANNIA.NS": "Britannia Industries",
    "NESTLEIND.NS": "Nestle India",
    "DIVISLAB.NS": "Divis Laboratories",
    "GRASIM.NS": "Grasim Industries",
    "CIPLA.NS": "Cipla",
    "DRREDDY.NS": "Dr Reddys Laboratories",
    "EICHERMOT.NS": "Eicher Motors",
    "APOLLOHOSP.NS": "Apollo Hospitals",
    "HEROMOTOCO.NS": "Hero MotoCorp",
    "BPCL.NS": "Bharat Petroleum",
    "TATACONSUM.NS": "Tata Consumer Products",
    "HDFCLIFE.NS": "HDFC Life Insurance",
    "BAJAJ-AUTO.NS": "Bajaj Auto",
    "WIPRO.NS": "Wipro",
    "UPL.NS": "UPL Limited",
}


@dataclass
class StockData:
    """Represents a single stock's daily performance."""
    ticker: str
    company_name: str
    current_price: float = 0.0
    previous_close: float = 0.0
    change_amount: float = 0.0
    change_percent: float = 0.0
    day_high: float = 0.0
    day_low: float = 0.0
    volume: int = 0
    market_cap: str = ""
    sector: str = ""
    pe_ratio: float = 0.0
    fifty_two_week_high: float = 0.0
    fifty_two_week_low: float = 0.0


@dataclass
class MarketSnapshot:
    """Complete market snapshot for the day."""
    top_gainers: list[StockData] = field(default_factory=list)
    top_losers: list[StockData] = field(default_factory=list)
    nifty_50_change: float = 0.0
    nifty_50_value: float = 0.0
    total_stocks_analyzed: int = 0
    market_breadth_positive: int = 0
    market_breadth_negative: int = 0
    timestamp: str = ""


def _format_market_cap(cap: float) -> str:
    """Convert market cap to human-readable format (in Crores)."""
    if cap <= 0:
        return "N/A"
    crores = cap / 1e7
    if crores >= 100000:
        return f"₹{crores / 100000:.2f} Lakh Cr"
    elif crores >= 1000:
        return f"₹{crores / 1000:.2f}K Cr"
    else:
        return f"₹{crores:.0f} Cr"


def _fetch_stock_data(ticker: str, company_name: str) -> StockData | None:
    """Fetch data for a single stock with error handling."""
    try:
        stock = yf.Ticker(ticker)
        info = stock.info

        current = info.get("currentPrice") or info.get("regularMarketPrice", 0)
        prev_close = info.get("previousClose") or info.get("regularMarketPreviousClose", 0)

        if not current or not prev_close:
            logger.warning("No price data for %s", ticker)
            return None

        change = current - prev_close
        change_pct = (change / prev_close) * 100 if prev_close else 0

        return StockData(
            ticker=ticker,
            company_name=company_name,
            current_price=round(current, 2),
            previous_close=round(prev_close, 2),
            change_amount=round(change, 2),
            change_percent=round(change_pct, 2),
            day_high=round(info.get("dayHigh", 0), 2),
            day_low=round(info.get("dayLow", 0), 2),
            volume=info.get("volume", 0),
            market_cap=_format_market_cap(info.get("marketCap", 0)),
            sector=info.get("sector", "Unknown"),
            pe_ratio=round(info.get("trailingPE", 0) or 0, 2),
            fifty_two_week_high=round(info.get("fiftyTwoWeekHigh", 0), 2),
            fifty_two_week_low=round(info.get("fiftyTwoWeekLow", 0), 2),
        )
    except Exception as exc:
        logger.warning("Failed to fetch %s: %s", ticker, exc)
        return None


def _fetch_nifty_index() -> tuple[float, float]:
    """Fetch Nifty 50 index value and daily change."""
    try:
        nifty = yf.Ticker("^NSEI")
        info = nifty.info
        current = info.get("regularMarketPrice", 0)
        prev = info.get("regularMarketPreviousClose", 0)
        change_pct = ((current - prev) / prev) * 100 if prev else 0
        return round(current, 2), round(change_pct, 2)
    except Exception as exc:
        logger.warning("Failed to fetch Nifty 50 index: %s", exc)
        return 0.0, 0.0


def fetch_market_snapshot(top_n: int = 5) -> MarketSnapshot:
    """
    Fetch daily performance of all Nifty 50 stocks.
    Returns top N gainers and top N losers with full metrics.
    """
    ist = timezone(timedelta(hours=5, minutes=30))
    now = datetime.now(ist)

    logger.info("Fetching market data for %d Nifty 50 stocks...", len(NIFTY_50_TICKERS))

    all_stocks: list[StockData] = []
    for ticker, name in NIFTY_50_TICKERS.items():
        data = _fetch_stock_data(ticker, name)
        if data:
            all_stocks.append(data)
        time.sleep(0.3)  # Rate limit safety for yfinance

    logger.info("Successfully fetched data for %d / %d stocks.", len(all_stocks), len(NIFTY_50_TICKERS))

    # Sort by percent change
    all_stocks.sort(key=lambda s: s.change_percent, reverse=True)

    positive = [s for s in all_stocks if s.change_percent > 0]
    negative = [s for s in all_stocks if s.change_percent < 0]

    # Fetch Nifty 50 index
    nifty_value, nifty_change = _fetch_nifty_index()

    snapshot = MarketSnapshot(
        top_gainers=all_stocks[:top_n],
        top_losers=all_stocks[-top_n:][::-1] if len(all_stocks) >= top_n else [],
        nifty_50_value=nifty_value,
        nifty_50_change=nifty_change,
        total_stocks_analyzed=len(all_stocks),
        market_breadth_positive=len(positive),
        market_breadth_negative=len(negative),
        timestamp=now.strftime("%Y-%m-%d %I:%M %p IST"),
    )

    logger.info(
        "Market snapshot: %d gainers, %d losers, Nifty: %.2f (%.2f%%)",
        len(positive), len(negative), nifty_value, nifty_change,
    )
    return snapshot


def format_snapshot_for_llm(snapshot: MarketSnapshot) -> str:
    """Convert a MarketSnapshot into a text block for LLM analysis."""
    lines: list[str] = []

    lines.append(f"=== NIFTY 50 INDEX ===")
    lines.append(f"Value: {snapshot.nifty_50_value} | Change: {snapshot.nifty_50_change}%")
    lines.append(f"Market Breadth: {snapshot.market_breadth_positive} up, {snapshot.market_breadth_negative} down")
    lines.append("")

    lines.append("=== TOP 5 GAINERS ===")
    for s in snapshot.top_gainers:
        lines.append(
            f"  {s.company_name} ({s.ticker}): ₹{s.current_price} | "
            f"+{s.change_percent}% | Vol: {s.volume:,} | "
            f"Sector: {s.sector} | PE: {s.pe_ratio} | MCap: {s.market_cap} | "
            f"52W H/L: ₹{s.fifty_two_week_high}/₹{s.fifty_two_week_low}"
        )
    lines.append("")

    lines.append("=== TOP 5 LOSERS ===")
    for s in snapshot.top_losers:
        lines.append(
            f"  {s.company_name} ({s.ticker}): ₹{s.current_price} | "
            f"{s.change_percent}% | Vol: {s.volume:,} | "
            f"Sector: {s.sector} | PE: {s.pe_ratio} | MCap: {s.market_cap} | "
            f"52W H/L: ₹{s.fifty_two_week_high}/₹{s.fifty_two_week_low}"
        )

    return "\n".join(lines)
