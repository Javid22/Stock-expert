"""
signal_engine.py – Layer 4: Rule-Based Signal Engine
======================================================
This is the expert rules layer (70% of the system).
Applies institutional-grade filters to decide BUY / SELL / WAIT.

Rules:
  BUY  → price above breakout_level AND volume_ratio ≥ 2.0 AND bias=BULLISH
  SELL → price below breakdown_level AND volume_ratio ≥ 2.0 AND bias=BEARISH
  WAIT → everything else (no confirmation)

Also filters out:
  - Near 52-week high with high VIX (risk of reversal)
  - Near 52-week low (avoid catching falling knife)
  - Day range < 0.5% (flat stock, no intraday opportunity)
"""

import logging
from dataclasses import dataclass
from enum import Enum

from level_calculator import StockLevels
from market_context import MarketContext

logger = logging.getLogger("stock-bot.signal")


class Signal(str, Enum):
    BUY  = "BUY"
    SELL = "SELL"
    WAIT = "WAIT"


@dataclass
class TradeSignal:
    ticker: str
    company_name: str
    signal: Signal
    current_price: float
    breakout_level: float
    breakdown_level: float
    pivot: float
    r1: float
    s1: float
    volume_ratio: float
    change_pct: float
    bias: str
    strength: str            # STRONG | MODERATE | WEAK
    rejection_reason: str    # Why WAIT was assigned (empty for BUY/SELL)
    near_52w_high: bool
    near_52w_low: bool
    sector: str = ""


# ── Signal thresholds ──────────────────────────────────────────────────────────
MIN_VOL_RATIO_CONFIRM = 2.0   # Volume must be 2× avg for confirmed signal
MIN_DAY_RANGE         = 0.5   # Minimum day range % for opportunity
STRONG_VOL_RATIO      = 3.0   # Volume ≥ 3× → STRONG signal


def _derive_signal(
    lvl: StockLevels,
    vol_ratio: float,
    ctx: MarketContext,
) -> tuple[Signal, str, str]:
    """
    Returns (signal, strength, rejection_reason).
    """
    # Gate 1: Avoid high-volatility days
    if ctx.market_type == "HIGH_VOLATILITY":
        return Signal.WAIT, "WEAK", "High VIX day — system in AVOID mode"

    # Gate 2: Flat stock
    if lvl.day_range_pct < MIN_DAY_RANGE:
        return Signal.WAIT, "WEAK", f"Day range {lvl.day_range_pct:.2f}% too small for intraday"

    # Gate 3: Falling knife
    if lvl.near_52w_low and lvl.change_pct < 0:
        return Signal.WAIT, "WEAK", "Near 52-week low with negative momentum — avoid"

    # Gate 4: Volume confirmation missing
    if vol_ratio < MIN_VOL_RATIO_CONFIRM:
        return Signal.WAIT, "WEAK", f"Volume ratio {vol_ratio:.1f}× below confirmation threshold {MIN_VOL_RATIO_CONFIRM}×"

    # Strategy alignment check
    if ctx.strategy == "BUY_BREAKOUT" and lvl.change_pct < 0:
        return Signal.WAIT, "WEAK", "Trending-up day but stock is negative — misaligned"
    if ctx.strategy == "SELL_BREAKDOWN" and lvl.change_pct > 0:
        return Signal.WAIT, "WEAK", "Trending-down day but stock is positive — misaligned"

    # ── BUY Signal ──────────────────────────────────────────────────────────
    if (
        lvl.bias == "BULLISH"
        and lvl.current_price >= lvl.breakout_level
        and lvl.change_pct >= 1.0
        and ctx.strategy in ("BUY_BREAKOUT", "RANGE_TRADE")
    ):
        strength = "STRONG" if vol_ratio >= STRONG_VOL_RATIO else "MODERATE"
        return Signal.BUY, strength, ""

    # ── SELL Signal ─────────────────────────────────────────────────────────
    if (
        lvl.bias == "BEARISH"
        and lvl.current_price <= lvl.breakdown_level
        and lvl.change_pct <= -1.0
        and ctx.strategy in ("SELL_BREAKDOWN", "RANGE_TRADE")
    ):
        strength = "STRONG" if vol_ratio >= STRONG_VOL_RATIO else "MODERATE"
        return Signal.SELL, strength, ""

    return Signal.WAIT, "WEAK", "Conditions not fully met — waiting for confirmation"


def generate_signals(
    levels: list[StockLevels],
    scanned_stocks: list,   # list[ScannedStock]
    ctx: MarketContext,
) -> list[TradeSignal]:
    """
    Generate trade signals for all scanned & leveled stocks.
    Returns only BUY/SELL signals by default, plus weak WAIT signals as context.
    """
    # Build a quick lookup: ticker → vol_ratio
    vol_map = {s.ticker: s.volume_ratio for s in scanned_stocks}
    sector_map = {s.ticker: s.sector for s in scanned_stocks}

    signals: list[TradeSignal] = []

    for lvl in levels:
        vol_ratio = vol_map.get(lvl.ticker, 1.0)
        signal, strength, reason = _derive_signal(lvl, vol_ratio, ctx)

        ts = TradeSignal(
            ticker=lvl.ticker,
            company_name=lvl.company_name,
            signal=signal,
            current_price=lvl.current_price,
            breakout_level=lvl.breakout_level,
            breakdown_level=lvl.breakdown_level,
            pivot=lvl.pivot,
            r1=lvl.r1,
            s1=lvl.s1,
            volume_ratio=vol_ratio,
            change_pct=lvl.change_pct,
            bias=lvl.bias,
            strength=strength,
            rejection_reason=reason,
            near_52w_high=lvl.near_52w_high,
            near_52w_low=lvl.near_52w_low,
            sector=sector_map.get(lvl.ticker, ""),
        )
        signals.append(ts)

    actionable = [s for s in signals if s.signal != Signal.WAIT]
    waiting    = [s for s in signals if s.signal == Signal.WAIT]

    logger.info(
        "Signal engine: %d BUY/SELL signals | %d WAIT",
        len(actionable), len(waiting),
    )

    # Return actionable first, then up to 5 WAIT as watchlist context
    return actionable + waiting[:5]
