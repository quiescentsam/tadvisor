"""Workflow-oriented CLI (no matching HTTP routes; async trade cycle harness)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os

from portfolio.loader import load_portfolio_config


def cmd_trade_run(args: argparse.Namespace) -> int:
    """Manual async trade cycle (`portfolio.workflow.trade_run`) — isolated registry per invocation."""
    os.environ.setdefault("MOCK_LLM", "true")
    from portfolio.workflow.market_data import MockMarketDataProvider
    from portfolio.workflow.registry import TradingWorkflowRegistry
    from portfolio.workflow.trade_run import run_trade_cycle

    reg = TradingWorkflowRegistry()
    cfg = load_portfolio_config(args.file)
    reg.register_config(cfg)
    pid = cfg.resolved_portfolio_id()
    market = MockMarketDataProvider(seed=args.seed)

    async def _run() -> object:
        return await run_trade_cycle(
            reg,
            pid,
            market=market,
            manual=True,
            dry_run_override=True if args.dry_run else None,
        )

    summary = asyncio.run(_run())
    print(json.dumps(summary.model_dump(mode="json"), indent=2))
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    p_tr = sub.add_parser(
        "trade-run",
        help="Run one manual trade cycle (async agents + mock execution; use --dry-run for no ledger writes)",
    )
    p_tr.add_argument("--file", required=True, help="Path to portfolio YAML")
    p_tr.add_argument("--dry-run", action="store_true", help="Simulate only (no ledger mutations)")
    p_tr.add_argument("--seed", type=int, default=42, help="Mock price RNG seed")
    p_tr.set_defaults(func=cmd_trade_run)
