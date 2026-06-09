"""Competitive analyser agent and tool tests."""

from __future__ import annotations

import os

os.environ.setdefault("MOCK_LLM", "true")

from agents.competitive_analyser import acompetitive_analyse, stub_competitive_analysis
from schemas.agent.outputs import PortfolioState
from tools.competitor_analysis import competitor_analysis_tool, resolve_peer_symbols


def test_resolve_peers_for_known_symbol() -> None:
    peers = resolve_peer_symbols("AAPL")
    assert "MSFT" in peers
    assert len(peers) == 4


def test_competitor_tool_returns_hours_and_days_moves() -> None:
    payload = competitor_analysis_tool.invoke({"symbol": "AAPL"})
    assert payload["symbol"] == "AAPL"
    assert payload["competitors"]
    assert "hours_change_pct" in payload["target"]
    assert "days_change_pct" in payload["target"]
    assert len(payload["peers"]) == len(payload["competitors"])


async def _run_mock() -> None:
    pf = PortfolioState(equity=100_000, cash=100_000, symbol="AAPL")
    out = await acompetitive_analyse("AAPL", pf)
    assert out.symbol == "AAPL"
    assert out.competitors
    assert out.competitive_pressure in ("low", "moderate", "high")


def test_mock_competitive_analyse() -> None:
    import asyncio

    asyncio.run(_run_mock())


def test_stub_competitive_analysis() -> None:
    pf = PortfolioState(equity=100_000, cash=100_000, symbol="TEST")
    out = stub_competitive_analysis(pf)
    assert out.competitors == []
    assert out.competitive_pressure == "low"
