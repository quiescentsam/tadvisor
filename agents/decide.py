"""Public entrypoint: BUY / SELL / HOLD from a portfolio snapshot.

Use :func:`decide` (sync) or :func:`adecide` (async) from CLI, API, or tests.
Portfolio simulation and workflows that need traces or :meth:`TradingOrchestrator.record_trade`
should construct :class:`agents.trading_orchestrator.TradingOrchestrator` or call
:func:`decide_with_trace` / :func:`adecide_with_trace`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from agents.memory.store import MemoryStore
from schemas.agent.outputs import (
    DecideStreamEvent,
    FinalTradingDecision,
    OrchestratorTrace,
    PortfolioState,
)

from agents.trading_orchestrator import TradingOrchestrator


def decide(
    portfolio: PortfolioState,
    *,
    memory: MemoryStore | None = None,
    portfolio_id: str | None = None,
) -> FinalTradingDecision:
    """Run the full agent chain synchronously; return BUY, SELL, or HOLD."""
    return TradingOrchestrator(memory=memory, portfolio_id=portfolio_id).run(portfolio)


async def adecide(
    portfolio: PortfolioState,
    *,
    memory: MemoryStore | None = None,
    portfolio_id: str | None = None,
) -> FinalTradingDecision:
    """Run the full agent chain asynchronously; return BUY, SELL, or HOLD."""
    return await TradingOrchestrator(memory=memory, portfolio_id=portfolio_id).arun(portfolio)


def decide_with_trace(
    portfolio: PortfolioState,
    *,
    memory: MemoryStore | None = None,
    portfolio_id: str | None = None,
) -> OrchestratorTrace:
    """Sync pipeline including research and risk stages (for ledgers / logging)."""
    return TradingOrchestrator(memory=memory, portfolio_id=portfolio_id).run_with_trace(portfolio)


async def adecide_with_trace(
    portfolio: PortfolioState,
    *,
    memory: MemoryStore | None = None,
    portfolio_id: str | None = None,
) -> OrchestratorTrace:
    """Async pipeline including research and risk stages."""
    return await TradingOrchestrator(memory=memory, portfolio_id=portfolio_id).arun_with_trace(
        portfolio
    )


async def adecide_stream(
    portfolio: PortfolioState,
    *,
    memory: MemoryStore | None = None,
    portfolio_id: str | None = None,
) -> AsyncIterator[DecideStreamEvent]:
    """Async stream: one event per agent stage, then ``done`` (memory persisted before ``done``)."""
    async for event in TradingOrchestrator(
        memory=memory,
        portfolio_id=portfolio_id,
    ).astream_trace(portfolio):
        yield event
