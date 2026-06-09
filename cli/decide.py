"""Decide entry path: one-shot BUY/SELL/HOLD (delegates to ``agents.decide``)."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys

from agents.decide import adecide_stream, decide

logger = logging.getLogger(__name__)


def _portfolio_from_args(args: argparse.Namespace):
    from schemas.agent.outputs import PortfolioState

    cash = args.cash if args.cash is not None else args.equity
    return PortfolioState(
        equity=args.equity,
        cash=cash,
        symbol=args.symbol,
        position_quantity=args.position_quantity,
        avg_entry_price=args.avg_entry_price,
        max_position_fraction=args.max_position_fraction,
        risk_budget_fraction=args.risk_budget_fraction,
    )


async def _run_stream(pf) -> int:
    async for event in adecide_stream(pf):
        print(json.dumps(event.model_dump(mode="json")), flush=True)
        if event.stage == "done":
            logger.info("Final decision: %s", event.payload.get("final", {}).get("decision"))
    return 0


def cmd_decide(args: argparse.Namespace) -> int:
    """Same inputs as ``POST /decide`` / ``PortfolioState``."""
    from config.settings import get_settings

    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        stream=sys.stdout,
        force=True,
    )
    pf = _portfolio_from_args(args)
    if args.stream:
        return asyncio.run(_run_stream(pf))

    out = decide(pf)
    logger.info("Final decision: %s", out.decision)
    print(json.dumps(out.model_dump(), indent=2))
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser(
        "decide",
        help="Run agents once: print FinalTradingDecision JSON (BUY / SELL / HOLD)",
    )
    p.add_argument("--symbol", default="AAPL", help="Ticker symbol")
    p.add_argument("--equity", type=float, default=1_000_000.0, help="Account equity")
    p.add_argument("--cash", type=float, default=None, help="Cash (defaults to equity)")
    p.add_argument("--qty", type=float, default=0.0, dest="position_quantity", help="Position quantity")
    p.add_argument("--avg-entry-price", type=float, default=None, dest="avg_entry_price")
    p.add_argument(
        "--max-position-fraction",
        type=float,
        default=0.2,
        help="Max position as fraction of equity (0–1)",
    )
    p.add_argument(
        "--risk-budget-fraction",
        type=float,
        default=0.05,
        help="Risk budget fraction (0–1)",
    )
    p.add_argument(
        "--stream",
        action="store_true",
        help="NDJSON: one line per stage (market_researcher, risk_advisor, senior_trader, done)",
    )
    p.set_defaults(func=cmd_decide)
