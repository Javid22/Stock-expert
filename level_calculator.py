"""
level_calculator.py – Layer 3: Key Level Calculator
=====================================================
For each scanned stock, identifies:
  - Yesterday's High / Low (prior session extremes)
  - Pivot Point (P), Resistance (R1, R2), Support (S1, S2)
  - 52-week proximity (near high / near low flags)
  - Day range midpoint
  - Breakout / breakdown reference levels
"""

import logging
from dataclasses import dataclass

from stock_scanner import ScannedStock

logger = logging.getLogger("stock-bot.levels")


@dataclass
class StockLevels:
    ticker: str
    company_name: str
    current_price: float
    prev_close: float
    change_pct: float

    # Day extremes (from live data — best proxy for yesterday H/L at pre-market)
    day_high: float
    day_low: float

    # Pivot-based levels (Classic Pivot using prev day H/L/C)
    pivot: float
    r1: float
    r2: float
    s1: float
    s2: float

    # Breakout / Breakdown reference
    breakout_level: float    # Price above which BUY signal triggers
    breakdown_level: float   # Price below which SELL signal triggers

    # Range
    day_range_pct: float     # (high - low) / prev_close * 100

    # 52-week proximity flags
    near_52w_high: bool      # Within 3% of 52W high
    near_52w_low: bool       # Within 3% of 52W low

    # Bias
    bias: str                # BULLISH | BEARISH | NEUTRAL


def _pivot_levels(high: float, low: float, close: float) -> tuple[float, float, float, float, float]:
    """Classic Pivot Point calculation."""
    if not high or not low or not close:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    p  = round((high + low + close) / 3, 2)
    r1 = round(2 * p - low, 2)
    r2 = round(p + (high - low), 2)
    s1 = round(2 * p - high, 2)
    s2 = round(p - (high - low), 2)
    return p, r1, r2, s1, s2


def _near_pct(price: float, ref: float, pct: float = 3.0) -> bool:
    if not ref or not price:
        return False
    return abs(price - ref) / ref * 100 <= pct


def calculate_levels(stock: ScannedStock) -> StockLevels:
    """
    Derive all key intraday levels for a single scanned stock.
    Since we don't have a separate historical feed, we use
    day_high / day_low / prev_close as the pivot inputs.
    """
    high  = stock.day_high  or stock.current_price * 1.005
    low   = stock.day_low   or stock.current_price * 0.995
    close = stock.prev_close or stock.current_price

    p, r1, r2, s1, s2 = _pivot_levels(high, low, close)

    # Breakout = just above day_high (0.15% buffer)
    breakout  = round(high * 1.0015, 2) if high else round(stock.current_price * 1.005, 2)
    # Breakdown = just below day_low (0.15% buffer)
    breakdown = round(low * 0.9985, 2) if low else round(stock.current_price * 0.995, 2)

    day_range_pct = round((high - low) / close * 100, 2) if close else 0.0

    near_high = _near_pct(stock.current_price, stock.fifty_two_week_high)
    near_low  = _near_pct(stock.current_price, stock.fifty_two_week_low)

    # Simple bias: price vs prev_close + pivot
    if stock.current_price > p and stock.change_pct > 0:
        bias = "BULLISH"
    elif stock.current_price < p and stock.change_pct < 0:
        bias = "BEARISH"
    else:
        bias = "NEUTRAL"

    return StockLevels(
        ticker=stock.ticker,
        company_name=stock.company_name,
        current_price=stock.current_price,
        prev_close=close,
        change_pct=stock.change_pct,
        day_high=high,
        day_low=low,
        pivot=p,
        r1=r1,
        r2=r2,
        s1=s1,
        s2=s2,
        breakout_level=breakout,
        breakdown_level=breakdown,
        day_range_pct=day_range_pct,
        near_52w_high=near_high,
        near_52w_low=near_low,
        bias=bias,
    )


def calculate_all_levels(stocks: list[ScannedStock]) -> list[StockLevels]:
    """Calculate levels for all scanned stocks."""
    levels = []
    for s in stocks:
        try:
            lvl = calculate_levels(s)
            levels.append(lvl)
            logger.debug(
                "%s → P=%.2f R1=%.2f S1=%.2f | bias=%s",
                s.ticker, lvl.pivot, lvl.r1, lvl.s1, lvl.bias,
            )
        except Exception as exc:
            logger.warning("Level calc failed for %s: %s", s.ticker, exc)
    logger.info("Calculated levels for %d stocks.", len(levels))
    return levels
