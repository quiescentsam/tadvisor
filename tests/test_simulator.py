"""End-to-end single-pass simulation with mock LLM."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("MOCK_LLM", "true")

from agents.memory.store import InMemoryStore
from agents.trading_orchestrator import TradingOrchestrator
from portfolio.loader import load_portfolio_config
from portfolio.metrics import max_drawdown
from portfolio.simulator import run_single_pass_simulation


def test_simulation_runs_with_trace(sample_portfolio_yaml) -> None:
    cfg = load_portfolio_config(sample_portfolio_yaml)
    mem = InMemoryStore()
    orch = TradingOrchestrator(memory=mem, portfolio_id=cfg.resolved_portfolio_id())
    prices = {s.upper(): 150.0 for s in cfg.list_of_assets}
    res = run_single_pass_simulation(cfg, orch, prices)
    assert res.steps
    assert res.equity_curve[-1] > 0
    assert max_drawdown(res.equity_curve) >= 0.0
    snap = mem.snapshot()
    assert snap["decisions"]
