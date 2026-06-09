"""Coordinator validation and graph routing."""

from __future__ import annotations

import asyncio
import os

import pytest

os.environ.setdefault("MOCK_LLM", "true")
os.environ["LANGFUSE_TRACING"] = "false"

from agents.coordinator import validate_portfolio, _mock_coordinate
from agents.decide import decide
from agents.trading_graph import _route_after_risk
from agents.trading_orchestrator import TradingOrchestrator
from schemas.agent.outputs import CoordinatorOutput, PortfolioState


def _clear_settings() -> None:
    from config.settings import get_settings

    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_settings() -> None:
    os.environ["MOCK_LLM"] = "true"
    os.environ.pop("TICKER_VALIDATE_TRADED", None)
    os.environ.pop("STOCK_EXCHANGES", None)
    _clear_settings()
    yield
    _clear_settings()


def test_validate_rejects_bad_symbol() -> None:
    pf = PortfolioState(equity=100_000, cash=100_000, symbol="")
    validation = validate_portfolio(pf)
    assert any("symbol" in e for e in validation.errors)
    plan = _mock_coordinate(pf)
    assert plan.valid is False
    assert not plan.run_market_researcher


def test_validate_full_pipeline_flat_book() -> None:
    pf = PortfolioState(equity=100_000, cash=100_000, symbol="aapl")
    plan = _mock_coordinate(pf)
    assert plan.valid is True
    assert plan.normalized_symbol == "AAPL"
    assert plan.run_market_researcher is True
    assert plan.run_risk_advisor is True
    assert plan.run_senior_trader is True


def test_validate_skips_research_when_position_and_cash() -> None:
    pf = PortfolioState(
        equity=100_000,
        cash=60_000,
        symbol="MSFT",
        position_quantity=100,
        avg_entry_price=400.0,
    )
    plan = _mock_coordinate(pf)
    assert plan.valid is True
    assert plan.run_market_researcher is False
    assert plan.run_risk_advisor is True


def test_reject_path_via_decide() -> None:
    _clear_settings()
    pf = PortfolioState(equity=100_000, cash=100_000, symbol="!!!")
    out = decide(pf)
    assert out.decision == "HOLD"
    assert "Coordinator rejected" in out.reasoning


def test_stream_includes_coordinator() -> None:
    _clear_settings()
    pf = PortfolioState(equity=100_000, cash=100_000, symbol="TEST")

    async def _stages() -> list[str]:
        orch = TradingOrchestrator()
        stages: list[str] = []
        async for ev in orch.astream_trace(pf):
            stages.append(ev.stage)
        return stages

    stages = asyncio.run(_stages())
    assert stages[0] == "coordinator"
    assert stages[-1] == "done"


def test_route_after_risk_respects_coordinator_flag() -> None:
    coord = CoordinatorOutput(
        valid=True,
        run_market_researcher=True,
        run_risk_advisor=True,
        run_senior_trader=False,
        rationale="research and risk only",
    )
    state = {
        "portfolio": PortfolioState(equity=100_000, cash=100_000, symbol="AAPL"),
        "coordinator": coord,
        "research": None,
        "risk": None,
        "final": None,
    }
    assert _route_after_risk(state) == "senior_stub"
    coord_senior = coord.model_copy(update={"run_senior_trader": True})
    state["coordinator"] = coord_senior
    assert _route_after_risk(state) == "senior_trader"


def test_skips_senior_trader_when_coordinator_flags_false(monkeypatch) -> None:
    _clear_settings()
    pf = PortfolioState(equity=100_000, cash=100_000, symbol="TEST")

    async def _fake_coordinate(portfolio: PortfolioState) -> CoordinatorOutput:
        return CoordinatorOutput(
            valid=True,
            normalized_symbol=portfolio.symbol,
            run_market_researcher=True,
            run_risk_advisor=True,
            run_senior_trader=False,
            rationale="test: skip senior",
        )

    monkeypatch.setattr("agents.trading_graph.acoordinate", _fake_coordinate)

    async def _run() -> tuple[list[str], str]:
        orch = TradingOrchestrator()
        stages: list[str] = []
        final_reason = ""
        async for ev in orch.astream_trace(pf):
            stages.append(ev.stage)
            if ev.stage == "senior_stub":
                final_reason = ev.payload["final"]["reasoning"]
            if ev.stage == "done":
                final_reason = ev.payload["final"]["reasoning"]
        return stages, final_reason

    stages, reasoning = asyncio.run(_run())
    assert "senior_trader" not in stages
    assert "senior_stub" in stages
    assert "skipped senior_trader" in reasoning
