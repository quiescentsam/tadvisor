"""Multi-symbol single-pass simulation using ``TradingOrchestrator`` + ledger."""

from __future__ import annotations

from dataclasses import dataclass

from agents.trading_orchestrator import TradingOrchestrator
from schemas.agent.outputs import OrchestratorTrace
from schemas.portfolio.config import PortfolioConfigRoot

from portfolio.book import PortfolioLedger
from portfolio.mapper import config_to_portfolio_state


@dataclass
class SimulationStepResult:
    symbol: str
    trace: OrchestratorTrace


@dataclass
class SimulationResult:
    portfolio_id: str
    portfolio_name: str
    equity_curve: list[float]
    steps: list[SimulationStepResult]


def run_single_pass_simulation(
    config: PortfolioConfigRoot,
    orch: TradingOrchestrator,
    prices: dict[str, float],
    ledger: PortfolioLedger | None = None,
) -> SimulationResult:
    """
    One bar per listed asset: mark → agents → apply decision at price.
    Mutates `ledger` in place.
    """
    ledger = ledger or PortfolioLedger.from_config(config)
    equity_curve: list[float] = [ledger.equity]
    steps: list[SimulationStepResult] = []

    for step_i, symbol in enumerate(config.list_of_assets):
        ledger.mark_to_market(prices)
        pf = config_to_portfolio_state(config, ledger, symbol)
        trace = orch.run_with_trace(pf)
        ledger.record_trace(step_i, symbol, trace)
        ledger.apply_decision(
            symbol=symbol,
            decision=trace.final.decision,
            price=float(prices.get(symbol, 100.0)),
            _step=step_i,
            config=config,
        )
        ledger.mark_to_market(prices)
        equity_curve.append(ledger.equity)
        steps.append(SimulationStepResult(symbol=symbol, trace=trace))

    return SimulationResult(
        portfolio_id=ledger.portfolio_id,
        portfolio_name=ledger.portfolio_name,
        equity_curve=equity_curve,
        steps=steps,
    )
