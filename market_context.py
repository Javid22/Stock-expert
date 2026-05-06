"""
market_context.py – Layer 1: Market Context Engine
====================================================
Determines the "kind of day" before any stock scanning.

Outputs:
  - market_type: TRENDING_UP | TRENDING_DOWN | RANGE_BOUND | HIGH_VOLATILITY
  - strategy:    BUY_BREAKOUT | SELL_BREAKDOWN | RANGE_TRADE | AVOID
  - day_risk:    LOW | MEDIUM | HIGH
  - global_cues: summary string
  - bank_nifty:  change %
  - india_vix:   value
"""

import logging
import time
from dataclasses import dataclass

import yfinance as yf

logger = logging.getLogger("stock-bot.market-context")

# Thresholds
STRONG_TREND_THRESHOLD = 0.6    # % Nifty change for strong trend
VIX_HIGH_THRESHOLD     = 20.0   # India VIX above this = high risk day
VIX_ELEVATED_THRESHOLD = 15.0   # India VIX above this = elevated risk


@dataclass
class MarketContext:
    nifty_value: float = 0.0
    nifty_change_pct: float = 0.0
    bank_nifty_value: float = 0.0
    bank_nifty_change_pct: float = 0.0
    india_vix: float = 0.0
    dow_change_pct: float = 0.0
    nasdaq_change_pct: float = 0.0
    market_type: str = "RANGE_BOUND"   # TRENDING_UP | TRENDING_DOWN | RANGE_BOUND | HIGH_VOLATILITY
    strategy: str = "RANGE_TRADE"      # BUY_BREAKOUT | SELL_BREAKDOWN | RANGE_TRADE | AVOID
    day_risk: str = "MEDIUM"           # LOW | MEDIUM | HIGH
    global_cue_summary: str = ""
    is_risk_day: bool = False
    risk_reason: str = ""


def _pct(current: float, prev: float) -> float:
    if not prev:
        return 0.0
    return round(((current - prev) / prev) * 100, 2)


def _safe_fetch(ticker_sym: str) -> tuple[float, float]:
    """Returns (current_price, change_pct). Falls back to (0, 0) on any error."""
    try:
        t = yf.Ticker(ticker_sym)
        info = t.info
        current = (
            info.get("regularMarketPrice")
            or info.get("currentPrice")
            or 0.0
        )
        prev = (
            info.get("regularMarketPreviousClose")
            or info.get("previousClose")
            or 0.0
        )
        return round(float(current), 2), _pct(current, prev)
    except Exception as exc:
        logger.warning("Failed to fetch %s: %s", ticker_sym, exc)
        return 0.0, 0.0


def _build_global_summary(dow_chg: float, nasdaq_chg: float) -> str:
    parts = []
    if dow_chg != 0:
        icon = "📈" if dow_chg > 0 else "📉"
        parts.append(f"Dow {icon} {dow_chg:+.2f}%")
    if nasdaq_chg != 0:
        icon = "📈" if nasdaq_chg > 0 else "📉"
        parts.append(f"Nasdaq {icon} {nasdaq_chg:+.2f}%")
    return " | ".join(parts) if parts else "Global data unavailable"


def _classify(nifty_chg: float, bnifty_chg: float, vix: float) -> tuple[str, str, str, bool, str]:
    """
    Returns (market_type, strategy, day_risk, is_risk_day, risk_reason).
    """
    risk_reasons = []
    is_risk = False

    # VIX-based risk
    if vix >= VIX_HIGH_THRESHOLD:
        risk_reasons.append(f"India VIX is very high at {vix:.1f} — extreme volatility expected")
        is_risk = True
    elif vix >= VIX_ELEVATED_THRESHOLD:
        risk_reasons.append(f"India VIX elevated at {vix:.1f} — increased volatility")

    # Divergence risk: Nifty and BankNifty moving opposite strongly
    if abs(nifty_chg - bnifty_chg) > 1.0:
        risk_reasons.append(
            f"Nifty ({nifty_chg:+.2f}%) and Bank Nifty ({bnifty_chg:+.2f}%) diverging strongly"
        )
        is_risk = True

    # Classify market type
    avg_change = (nifty_chg + bnifty_chg) / 2

    if vix >= VIX_HIGH_THRESHOLD:
        market_type = "HIGH_VOLATILITY"
        strategy    = "AVOID"
        day_risk    = "HIGH"
    elif avg_change >= STRONG_TREND_THRESHOLD:
        market_type = "TRENDING_UP"
        strategy    = "BUY_BREAKOUT"
        day_risk    = "LOW" if vix < VIX_ELEVATED_THRESHOLD else "MEDIUM"
    elif avg_change <= -STRONG_TREND_THRESHOLD:
        market_type = "TRENDING_DOWN"
        strategy    = "SELL_BREAKDOWN"
        day_risk    = "MEDIUM" if vix < VIX_HIGH_THRESHOLD else "HIGH"
    else:
        market_type = "RANGE_BOUND"
        strategy    = "RANGE_TRADE"
        day_risk    = "MEDIUM"

    risk_reason = " | ".join(risk_reasons) if risk_reasons else ""
    return market_type, strategy, day_risk, is_risk, risk_reason


def fetch_market_context() -> MarketContext:
    """
    Fetch Nifty 50, Bank Nifty, India VIX, and global indices.
    Returns a MarketContext with day classification.
    """
    logger.info("Fetching market context (Nifty, BankNifty, VIX, Globals)...")

    nifty_val,   nifty_chg   = _safe_fetch("^NSEI")
    time.sleep(0.3)
    bnifty_val,  bnifty_chg  = _safe_fetch("^NSEBANK")
    time.sleep(0.3)
    vix_val,     _           = _safe_fetch("^INDIAVIX")
    time.sleep(0.3)
    _,           dow_chg     = _safe_fetch("^DJI")
    time.sleep(0.3)
    _,           nasdaq_chg  = _safe_fetch("^IXIC")

    market_type, strategy, day_risk, is_risk, risk_reason = _classify(
        nifty_chg, bnifty_chg, vix_val
    )

    global_summary = _build_global_summary(dow_chg, nasdaq_chg)

    ctx = MarketContext(
        nifty_value=nifty_val,
        nifty_change_pct=nifty_chg,
        bank_nifty_value=bnifty_val,
        bank_nifty_change_pct=bnifty_chg,
        india_vix=vix_val,
        dow_change_pct=dow_chg,
        nasdaq_change_pct=nasdaq_chg,
        market_type=market_type,
        strategy=strategy,
        day_risk=day_risk,
        global_cue_summary=global_summary,
        is_risk_day=is_risk,
        risk_reason=risk_reason,
    )

    logger.info(
        "Market context: type=%s | strategy=%s | risk=%s | VIX=%.1f | Nifty=%+.2f%% | BankNifty=%+.2f%%",
        market_type, strategy, day_risk, vix_val, nifty_chg, bnifty_chg,
    )
    return ctx
