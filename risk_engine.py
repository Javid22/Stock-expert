"""
risk_engine.py – Layer 6: Risk & Trade Plan Engine
====================================================
For every confirmed BUY/SELL signal, calculates:
  - Entry price
  - Stop Loss (SL) — below structure for BUY, above for SELL
  - Target 1 (1:1 R:R)
  - Target 2 (1:2 R:R) — expert standard
  - Position size guidance (% of capital at 1% account risk)
  - R:R ratio

Expert rules:
  - SL = below pivot/support (BUY) or above resistance (SELL)
  - SL must be ≤ 1.5% from entry (intraday discipline)
  - Target = at least 2× the risk (R:R ≥ 1:2)
"""

import logging
from dataclasses import dataclass

from signal_engine import TradeSignal, Signal

logger = logging.getLogger("stock-bot.risk")

MAX_INTRADAY_SL_PCT = 1.5   # SL must not be wider than 1.5% from entry
MIN_RR_RATIO        = 2.0   # Minimum Risk:Reward ratio to take the trade


@dataclass
class TradePlan:
    ticker: str
    company_name: str
    signal: Signal
    entry: float
    stop_loss: float
    target1: float          # 1:1 R:R
    target2: float          # 1:2 R:R  ← minimum expert standard
    risk_per_share: float
    rr_ratio: float
    sl_pct: float           # Stop loss % from entry
    position_size_hint: str # e.g. "Risk ₹1000/trade → buy ~X shares"
    strength: str
    sector: str
    change_pct: float
    volume_ratio: float
    pivot: float
    near_52w_high: bool
    near_52w_low: bool
    rejection_reason: str   # Populated if trade plan was rejected


def _build_plan(ts: TradeSignal, capital_per_trade: float = 100000) -> TradePlan:
    """
    Build a trade plan from a signal. capital_per_trade is the assumed trade capital
    for position size guidance (default ₹1 lakh).
    """
    entry = ts.current_price

    if ts.signal == Signal.BUY:
        # SL = below S1 (support) with a 0.2% buffer
        raw_sl   = round(ts.s1 * 0.998, 2)
        sl_pct   = round((entry - raw_sl) / entry * 100, 2)

        # Cap SL to MAX_INTRADAY_SL_PCT
        if sl_pct > MAX_INTRADAY_SL_PCT:
            raw_sl = round(entry * (1 - MAX_INTRADAY_SL_PCT / 100), 2)
            sl_pct = MAX_INTRADAY_SL_PCT

        risk_per_share = round(entry - raw_sl, 2)
        target1 = round(entry + risk_per_share, 2)
        target2 = round(entry + 2 * risk_per_share, 2)

    elif ts.signal == Signal.SELL:
        # SL = above R1 (resistance) with a 0.2% buffer
        raw_sl   = round(ts.r1 * 1.002, 2)
        sl_pct   = round((raw_sl - entry) / entry * 100, 2)

        if sl_pct > MAX_INTRADAY_SL_PCT:
            raw_sl = round(entry * (1 + MAX_INTRADAY_SL_PCT / 100), 2)
            sl_pct = MAX_INTRADAY_SL_PCT

        risk_per_share = round(raw_sl - entry, 2)
        target1 = round(entry - risk_per_share, 2)
        target2 = round(entry - 2 * risk_per_share, 2)

    else:
        return TradePlan(
            ticker=ts.ticker, company_name=ts.company_name, signal=ts.signal,
            entry=entry, stop_loss=0, target1=0, target2=0,
            risk_per_share=0, rr_ratio=0, sl_pct=0,
            position_size_hint="No trade", strength=ts.strength,
            sector=ts.sector, change_pct=ts.change_pct,
            volume_ratio=ts.volume_ratio, pivot=ts.pivot,
            near_52w_high=ts.near_52w_high, near_52w_low=ts.near_52w_low,
            rejection_reason=ts.rejection_reason,
        )

    rr_ratio = round(2 * risk_per_share / risk_per_share, 1) if risk_per_share else 0

    # Position size: risk ₹1,000 per trade at 1% account risk
    account_risk_inr = capital_per_trade * 0.01    # 1% of capital
    qty = int(account_risk_inr / risk_per_share) if risk_per_share else 0
    position_size_hint = (
        f"1% risk of ₹{capital_per_trade:,.0f} = ₹{account_risk_inr:.0f} "
        f"→ ~{qty} shares"
    )

    # Reject if R:R too low
    if rr_ratio < MIN_RR_RATIO:
        rejection_reason = f"R:R {rr_ratio}:1 below minimum {MIN_RR_RATIO}:1 — skip"
    else:
        rejection_reason = ""

    return TradePlan(
        ticker=ts.ticker,
        company_name=ts.company_name,
        signal=ts.signal,
        entry=entry,
        stop_loss=raw_sl,
        target1=target1,
        target2=target2,
        risk_per_share=risk_per_share,
        rr_ratio=rr_ratio,
        sl_pct=sl_pct,
        position_size_hint=position_size_hint,
        strength=ts.strength,
        sector=ts.sector,
        change_pct=ts.change_pct,
        volume_ratio=ts.volume_ratio,
        pivot=ts.pivot,
        near_52w_high=ts.near_52w_high,
        near_52w_low=ts.near_52w_low,
        rejection_reason=rejection_reason,
    )


def build_trade_plans(signals: list[TradeSignal]) -> list[TradePlan]:
    """
    Build trade plans for all BUY/SELL signals.
    Returns only plans that pass the R:R gate.
    """
    plans: list[TradePlan] = []
    for ts in signals:
        if ts.signal == Signal.WAIT:
            continue
        plan = _build_plan(ts)
        if not plan.rejection_reason:
            plans.append(plan)
            logger.info(
                "[PLAN] %s %s | Entry=₹%.2f SL=₹%.2f T2=₹%.2f | R:R=1:%.1f | SL=%.2f%%",
                ts.signal, ts.ticker,
                plan.entry, plan.stop_loss, plan.target2, plan.rr_ratio, plan.sl_pct,
            )
        else:
            logger.info("Rejected plan for %s: %s", ts.ticker, plan.rejection_reason)

    return plans
