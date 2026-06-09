"""Tests for decide streaming (LangGraph updates + NDJSON events)."""

from __future__ import annotations

import asyncio
import json
import os

os.environ.setdefault("MOCK_LLM", "true")
os.environ["LANGFUSE_TRACING"] = "false"

from agents.decide import adecide_stream
from agents.trading_orchestrator import TradingOrchestrator
from schemas.agent.outputs import DecideStreamEvent, PortfolioState


def _clear_settings() -> None:
    from config.settings import get_settings

    get_settings.cache_clear()


def test_astream_trace_emits_stages_and_persists() -> None:
    _clear_settings()
    pf = PortfolioState(equity=100_000.0, cash=100_000.0, symbol="TEST")
    mem = TradingOrchestrator()._memory  # noqa: SLF001
    before = len(mem.snapshot()["agent_outputs"])

    async def _collect() -> list[DecideStreamEvent]:
        orch = TradingOrchestrator()
        events: list[DecideStreamEvent] = []
        async for event in orch.astream_trace(pf):
            events.append(event)
        return events

    events = asyncio.run(_collect())

    assert events[0].stage == "coordinator"
    assert "coordinator" in events[0].payload
    stage_names = [e.stage for e in events]
    assert stage_names[-1] == "done"
    assert "market_researcher" in stage_names or "research_stub" in stage_names
    assert "competitive_analyser" not in stage_names
    assert "risk_advisor" in stage_names
    assert "senior_trader" in stage_names
    research_ev = next(e for e in events if e.stage in ("market_researcher", "research_stub"))
    assert "research" in research_ev.payload
    research_payload = research_ev.payload["research"]
    if research_ev.stage == "market_researcher":
        assert research_payload.get("competitive") is not None
        assert research_payload["competitive"]["symbol"]
    risk_ev = next(e for e in events if e.stage == "risk_advisor")
    assert "risk" in risk_ev.payload
    senior_ev = next(e for e in events if e.stage == "senior_trader")
    assert "final" in senior_ev.payload
    if events[-1].payload["research"].get("competitive"):
        assert events[-1].payload["research"]["competitive"]["symbol"]
    assert events[-1].payload["final"]["decision"] in ("BUY", "SELL", "HOLD")

    after = len(mem.snapshot()["agent_outputs"])
    assert after >= before + 2


def test_adecide_stream_ndjson_serializable() -> None:
    _clear_settings()
    pf = PortfolioState(equity=50_000.0, cash=50_000.0, symbol="AAPL")

    async def _lines() -> list[str]:
        out: list[str] = []
        async for event in adecide_stream(pf):
            out.append(json.dumps(event.model_dump(mode="json")))
        return out

    lines = asyncio.run(_lines())
    assert len(lines) >= 4
    parsed = [json.loads(line) for line in lines]
    assert parsed[-1]["stage"] == "done"
