"""Minimal mock backtest loop over deterministic symbols."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path

_root = Path(__file__).resolve().parents[1]
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from orchestrator.trading_orchestrator import TradingOrchestrator
from portfolio.mapper import config_to_portfolio_state
from schemas.agent_outputs import FinalTradingDecision, PortfolioState

logger = logging.getLogger(__name__)


@dataclass
class BacktestResult:
    symbol: str
    decisions: list[FinalTradingDecision]


def run_simple_backtest(
    symbols: list[str],
    equity: float = 1_000_000.0,
    *,
    portfolio_yaml: str | None = None,
) -> list[BacktestResult]:
    """
    Iterate symbols sequentially. If `portfolio_yaml` is set, builds each
    `PortfolioState` from a shared in-memory ledger + validated YAML config
    (still a scaffold; see `portfolio.simulator` for full single-pass sim).
    Otherwise uses a fresh flat portfolio per symbol (legacy behavior).
    """
    orch = TradingOrchestrator()
    results: list[BacktestResult] = []

    ledger = None
    cfg = None
    if portfolio_yaml:
        from portfolio.loader import load_portfolio_config
        from portfolio.ledger import PortfolioLedger

        cfg = load_portfolio_config(portfolio_yaml)
        ledger = PortfolioLedger.from_config(cfg)

    for sym in symbols:
        if cfg is not None and ledger is not None:
            pf = config_to_portfolio_state(cfg, ledger, sym)
        else:
            pf = PortfolioState(
                equity=equity,
                cash=equity,
                symbol=sym,
                position_quantity=0.0,
                avg_entry_price=None,
                max_position_fraction=0.2,
                risk_budget_fraction=0.05,
            )
        decision = orch.run(pf)
        logger.info("Backtest step symbol=%s decision=%s", sym, decision.decision)
        results.append(BacktestResult(symbol=sym, decisions=[decision]))
    return results


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Mock backtest scaffold")
    parser.add_argument(
        "--symbols",
        default="AAPL,MSFT,NVDA",
        help="Comma-separated symbols (ignored when --portfolio-yaml is set)",
    )
    parser.add_argument(
        "--portfolio-yaml",
        default=None,
        help="Path to portfolio YAML; uses list_of_assets and initial_capital",
    )
    args = parser.parse_args()
    if args.portfolio_yaml:
        from portfolio.loader import load_portfolio_config

        cfg = load_portfolio_config(args.portfolio_yaml)
        syms = [str(s) for s in cfg.list_of_assets]
        equity = float(cfg.initial_capital)
    else:
        syms = [s.strip() for s in args.symbols.split(",") if s.strip()]
        equity = 1_000_000.0
    out = run_simple_backtest(syms, equity, portfolio_yaml=args.portfolio_yaml)
    print(json.dumps([r.decisions[0].model_dump() for r in out], indent=2))


if __name__ == "__main__":
    main()
