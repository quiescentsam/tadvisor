"""Portfolio registry CLI (load, simulate, status, compare, run-parallel)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from agents.trading_orchestrator import TradingOrchestrator
from agents.memory.store import InMemoryStore
from portfolio.book import PortfolioLedger
from portfolio.loader import load_portfolio_config
from portfolio.metrics import compare_metrics, max_drawdown, sharpe_ratio, total_return
from portfolio.runtime import default_registry as _REGISTRY
from portfolio.simulator import run_single_pass_simulation

from cli.utils import parse_prices


def cmd_load(args: argparse.Namespace) -> int:
    cfg = load_portfolio_config(args.file)
    pid = _REGISTRY.register(cfg)
    print(json.dumps({"portfolio_id": pid, "portfolio_name": cfg.portfolio_name}, indent=2))
    return 0


def cmd_simulate(args: argparse.Namespace) -> int:
    ent = _REGISTRY.get(args.id)
    config = ent["config"]
    from schemas.portfolio.config import PortfolioConfigRoot

    assert isinstance(config, PortfolioConfigRoot)
    prices = parse_prices(args.prices, list(config.list_of_assets))
    res = _REGISTRY.run_simulation(args.id, prices, reset=args.reset)
    metrics = {
        "max_drawdown": max_drawdown(res.equity_curve),
        "total_return": total_return(res.equity_curve),
        "sharpe": sharpe_ratio(res.equity_curve),
        "final_equity": res.equity_curve[-1] if res.equity_curve else 0.0,
    }
    print(json.dumps({"portfolio_id": res.portfolio_id, "metrics": metrics}, indent=2))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    ent = _REGISTRY.get(args.id)
    config = ent["config"]
    from schemas.portfolio.config import PortfolioConfigRoot

    assert isinstance(config, PortfolioConfigRoot)
    prices = parse_prices(args.prices, list(config.list_of_assets))
    st = _REGISTRY.status(args.id, prices)
    print(st.model_dump_json(indent=2))
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    ids = [x.strip() for x in args.ids.split(",") if x.strip()]
    rows: dict[str, dict[str, float]] = {}
    for pid in ids:
        ent = _REGISTRY.get(pid)
        config = ent["config"]
        from schemas.portfolio.config import PortfolioConfigRoot

        assert isinstance(config, PortfolioConfigRoot)
        prices = parse_prices(args.prices, list(config.list_of_assets))
        res = _REGISTRY.run_simulation(pid, prices, reset=True)
        rows[pid] = {
            "max_drawdown": max_drawdown(res.equity_curve),
            "total_return": total_return(res.equity_curve),
            "sharpe": sharpe_ratio(res.equity_curve),
            "final_equity": res.equity_curve[-1] if res.equity_curve else 0.0,
        }
    ranked = compare_metrics(rows, args.metric)
    print(json.dumps({"metric": args.metric, "ranking": ranked, "rows": rows}, indent=2))
    return 0


def cmd_run_parallel(args: argparse.Namespace) -> int:
    os.environ.setdefault("MOCK_LLM", "true")
    from glob import glob

    paths = sorted(Path(p).resolve() for p in glob(args.glob))
    if not paths:
        print(json.dumps({"detail": "no configs matched"}, indent=2))
        return 1

    async def _one(cfg_path: Path) -> dict[str, object]:
        cfg = load_portfolio_config(cfg_path)
        mem = InMemoryStore()
        orch = TradingOrchestrator(memory=mem, portfolio_id=cfg.resolved_portfolio_id())
        prices = {s.upper(): 100.0 + hash(s) % 17 for s in cfg.list_of_assets}
        ledger = PortfolioLedger.from_config(cfg)
        loop = asyncio.get_event_loop()

        def _work() -> object:
            return run_single_pass_simulation(cfg, orch, prices, ledger=ledger)

        res = await loop.run_in_executor(None, _work)
        return {
            "portfolio_id": res.portfolio_id,
            "max_drawdown": max_drawdown(res.equity_curve),
            "final_equity": res.equity_curve[-1],
        }

    async def _run_all() -> list[dict[str, object]]:
        return await asyncio.gather(*[_one(p) for p in paths])

    out = asyncio.run(_run_all())
    print(json.dumps(out, indent=2))
    return 0


def register(sub: argparse._SubParsersAction) -> None:
    p_load = sub.add_parser("load", help="Validate YAML and register portfolio in-process")
    p_load.add_argument("--file", required=True, help="Path to portfolio YAML")
    p_load.set_defaults(func=cmd_load)

    p_sim = sub.add_parser("simulate", help="Run single-pass simulation for a registered portfolio")
    p_sim.add_argument("--id", required=True, dest="id", help="portfolio_id")
    p_sim.add_argument(
        "--prices",
        default=None,
        help="Comma TICK:PX pairs, e.g. AAPL:190,MSFT:410",
    )
    p_sim.add_argument("--reset", action="store_true", help="Reset ledger before run")
    p_sim.set_defaults(func=cmd_simulate)

    p_st = sub.add_parser("status", help="Print PortfolioStatus JSON")
    p_st.add_argument("--id", required=True, dest="id")
    p_st.add_argument("--prices", default=None)
    p_st.set_defaults(func=cmd_status)

    p_cmp = sub.add_parser("compare", help="Compare metrics across registered portfolio ids")
    p_cmp.add_argument("--ids", required=True, help="Comma-separated portfolio ids")
    p_cmp.add_argument("--prices", default=None)
    p_cmp.add_argument("--metric", default="max_drawdown", help="Sort key: max_drawdown, sharpe, ...")
    p_cmp.set_defaults(func=cmd_compare)

    p_par = sub.add_parser("run-parallel", help="Load many YAMLs and simulate concurrently (executor)")
    p_par.add_argument("--glob", required=True, help="Glob for portfolio YAML files")
    p_par.set_defaults(func=cmd_run_parallel)
