"""Tests for portfolio.workflow trade_run, idempotency, status APIs, and parallel runs."""

from __future__ import annotations

import asyncio
from pathlib import Path

import yaml

from portfolio.loader import load_portfolio_config
from portfolio.workflow.market_data import MockMarketDataProvider
from portfolio.workflow.registry import TradingWorkflowRegistry
from portfolio.workflow.status import get_last_run_summary, get_portfolio_status, get_trade_history
from portfolio.workflow.trade_run import (
    TradeRunSettings,
    compute_scheduled_run_window_id,
    run_all_portfolios_parallel,
    run_trade_cycle,
)


def _minimal_yaml(tmp_path: Path, pid: str = "wf_test_pf") -> Path:
    doc = {
        "schema_version": 1,
        "portfolio_name": "Workflow Test",
        "portfolio_id": pid,
        "list_of_assets": ["AAA", "BBB"],
        "initial_capital": 10_000.0,
        "position_sizing_strategy": {"type": "fixed_percentage", "fraction": 0.05},
        "risk_tolerance": "low",
        "max_drawdown_threshold": 0.5,
        "stop_loss_rules": [],
        "take_profit_rules": [],
        "trade_frequency": "hourly",
        "rebalancing_frequency": "none",
        "max_positions_allowed": 5,
        "execution_schedule": {"interval_seconds": 3600, "dry_run": False},
    }
    p = tmp_path / f"{pid}.yaml"
    p.write_text(yaml.safe_dump(doc), encoding="utf-8")
    return p


def test_compute_run_window_stable() -> None:
    from datetime import datetime, timezone

    t = datetime(2026, 5, 13, 12, 34, 56, tzinfo=timezone.utc)
    w1 = compute_scheduled_run_window_id("pf", t, 3600)
    assert "sched:pf:" in w1


async def _run_cycle(tmp_path: Path) -> None:
    p = _minimal_yaml(tmp_path)
    cfg = load_portfolio_config(p)
    reg = TradingWorkflowRegistry()
    reg.register_config(cfg)
    pid = cfg.resolved_portfolio_id()
    m = MockMarketDataProvider(seed=1)
    s = await run_trade_cycle(reg, pid, market=m, manual=True)
    assert s.portfolio_id == pid
    assert s.symbols_evaluated == 2
    assert s.skipped_idempotent is False
    prices = await m.get_last_prices(cfg.list_of_assets)
    book = get_portfolio_status(reg, pid, prices=dict(prices))
    assert book.portfolio_id == pid
    last = get_last_run_summary(reg, pid)
    assert last is not None
    assert last.correlation_id == s.correlation_id
    hist = get_trade_history(reg, pid)
    assert isinstance(hist, list)


def test_trade_run_manual_smoke(tmp_path: Path) -> None:
    asyncio.run(_run_cycle(tmp_path))


def test_idempotent_scheduled_window(tmp_path: Path) -> None:
    p = _minimal_yaml(tmp_path, pid="idem_pf")
    cfg = load_portfolio_config(p)
    reg = TradingWorkflowRegistry()
    reg.register_config(cfg)
    pid = cfg.resolved_portfolio_id()
    m = MockMarketDataProvider(seed=2)

    async def _twice() -> None:
        s1 = await run_trade_cycle(reg, pid, market=m, manual=False, settings=TradeRunSettings(default_interval_seconds=3600))
        s2 = await run_trade_cycle(reg, pid, market=m, manual=False, settings=TradeRunSettings(default_interval_seconds=3600))
        assert s1.skipped_idempotent is False
        assert s2.skipped_idempotent is True

    asyncio.run(_twice())


def test_parallel_two_portfolios(tmp_path: Path) -> None:
    reg = TradingWorkflowRegistry()
    for name in ("pa", "pb"):
        p = _minimal_yaml(tmp_path, pid=name)
        reg.register_config(load_portfolio_config(p))

    async def _run() -> None:
        out = await run_all_portfolios_parallel(reg, manual=True, market=MockMarketDataProvider(seed=3))
        assert len(out) == 2

    asyncio.run(_run())
