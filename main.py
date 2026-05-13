"""CLI entrypoint for a single orchestrated decision."""

from __future__ import annotations

import argparse
import json
import logging
import sys

from config.settings import get_settings
from orchestrator.trading_orchestrator import TradingOrchestrator
from schemas.agent_outputs import PortfolioState


def configure_logging() -> None:
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        stream=sys.stdout,
    )


def main() -> None:
    configure_logging()
    logger = logging.getLogger("main")
    parser = argparse.ArgumentParser(description="Run multi-agent trading orchestrator once.")
    parser.add_argument("--symbol", default="AAPL", help="Ticker symbol")
    parser.add_argument("--equity", type=float, default=1_000_000.0, help="Account equity")
    parser.add_argument("--cash", type=float, default=None, help="Cash (defaults to equity)")
    parser.add_argument("--qty", type=float, default=0.0, dest="position_quantity", help="Position qty")
    args = parser.parse_args()
    cash = args.cash if args.cash is not None else args.equity
    pf = PortfolioState(
        equity=args.equity,
        cash=cash,
        symbol=args.symbol,
        position_quantity=args.position_quantity,
        avg_entry_price=None,
        max_position_fraction=0.2,
        risk_budget_fraction=0.05,
    )
    orch = TradingOrchestrator()
    decision = orch.run(pf)
    logger.info("Final decision: %s", decision.decision)
    print(json.dumps(decision.model_dump(), indent=2))


if __name__ == "__main__":
    main()
