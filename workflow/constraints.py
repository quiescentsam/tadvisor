"""Validate or adjust agent decisions against portfolio policy before execution."""

from __future__ import annotations

import logging
from typing import Literal

from schemas.agent_outputs import FinalTradingDecision, OrchestratorTrace, RiskAssessmentOutput
from schemas.portfolio_config import PortfolioConfigRoot

from portfolio.ledger import PortfolioLedger

logger = logging.getLogger(__name__)

Decision = Literal["BUY", "SELL", "HOLD"]


def count_distinct_positions(ledger: PortfolioLedger) -> int:
    return sum(1 for _s, p in ledger.positions.items() if float(p.get("quantity") or 0.0) > 0)


def validate_and_resolve_decision(
    *,
    config: PortfolioConfigRoot,
    ledger: PortfolioLedger,
    symbol: str,
    trace: OrchestratorTrace,
) -> tuple[Decision, list[str]]:
    """
    Returns (effective_decision, violation_messages).
    Does not mutate ledger.
    """
    violations: list[str] = []
    d = trace.final.decision
    risk: RiskAssessmentOutput = trace.risk

    dd = ledger.drawdown()
    if dd > config.max_drawdown_threshold and d == "BUY":
        violations.append(f"drawdown {dd:.4f} exceeds threshold {config.max_drawdown_threshold}")
        d = "HOLD"

    if not risk.safe_to_trade and d == "BUY":
        violations.append("risk_advisor marked not safe_to_trade for BUY")
        d = "HOLD"

    pos = ledger.positions.get(symbol)
    qty = float(pos["quantity"]) if pos else 0.0
    if d == "BUY" and qty <= 0:
        n = count_distinct_positions(ledger)
        if n >= config.max_positions_allowed:
            violations.append(
                f"max_positions_allowed={config.max_positions_allowed} reached; cannot open new symbol",
            )
            d = "HOLD"

    if d == "SELL" and qty <= 0 and not config.advanced.short_selling_allowed:
        violations.append("SELL with flat position and short selling disabled")
        d = "HOLD"

    if violations:
        logger.info("Constraints adjusted decision for %s: %s -> %s (%s)", symbol, trace.final.decision, d, violations)
    return d, violations
