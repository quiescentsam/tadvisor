"""Sequential orchestration: Research → Risk → Senior Trader."""

from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable, TypeVar

from agents.market_researcher import aresearch, build_market_researcher_runnable
from agents.risk_advisor import arisk_assess, build_risk_advisor_runnable
from agents.senior_trader import adecide as senior_adecide
from agents.senior_trader import build_senior_trader_runnable
from agents.memory.store import MemoryStore, get_memory_store
from schemas.agent.outputs import (
    FinalTradingDecision,
    MarketResearchOutput,
    OrchestratorTrace,
    PortfolioState,
    RiskAssessmentOutput,
)

logger = logging.getLogger(__name__)
T = TypeVar("T")


class TradingOrchestrator:
    """
    Coordinates agents with structured Pydantic payloads between stages.
    Persists snapshots to the optional memory layer.
    """

    def __init__(
        self,
        memory: MemoryStore | None = None,
        portfolio_id: str | None = None,
    ) -> None:
        self._memory = memory or get_memory_store()
        self._portfolio_id = portfolio_id
        self._research = build_market_researcher_runnable()
        self._risk = build_risk_advisor_runnable()
        self._senior = build_senior_trader_runnable()

    def _tag(self, record: dict[str, Any]) -> dict[str, Any]:
        if self._portfolio_id:
            out = dict(record)
            out.setdefault("portfolio_id", self._portfolio_id)
            return out
        return record

    def _langfuse_run_metadata(self, portfolio: PortfolioState) -> dict[str, Any]:
        meta: dict[str, Any] = {"symbol": portfolio.symbol}
        if self._portfolio_id:
            meta["portfolio_id"] = self._portfolio_id
        return meta

    def _lf_stage(
        self,
        lf: Any | None,
        name: str,
        fn: Callable[[], T],
        output_fn: Callable[[T], dict[str, Any]],
    ) -> T:
        if lf is None:
            out = fn()
            return out
        with lf.start_as_current_observation(as_type="span", name=name) as sp:
            out = fn()
            sp.update(output=output_fn(out))
            return out

    async def _alf_stage(
        self,
        lf: Any | None,
        name: str,
        fn: Callable[[], Awaitable[T]],
        output_fn: Callable[[T], dict[str, Any]],
    ) -> T:
        if lf is None:
            out = await fn()
            return out
        with lf.start_as_current_observation(as_type="span", name=name) as sp:
            out = await fn()
            sp.update(output=output_fn(out))
            return out

    def _run_stages_sync(
        self,
        portfolio: PortfolioState,
        symbol: str,
        lf: Any | None,
    ) -> OrchestratorTrace:
        research = self._lf_stage(
            lf,
            "market_researcher",
            lambda: self._research.invoke({"symbol": symbol, "portfolio": portfolio}),
            lambda r: r.model_dump(mode="json"),
        )
        assert isinstance(research, MarketResearchOutput)
        self._persist_agent("market_researcher", research.model_dump(mode="json"))

        risk = self._lf_stage(
            lf,
            "risk_advisor",
            lambda: self._risk.invoke({"research": research, "portfolio": portfolio}),
            lambda r: r.model_dump(mode="json"),
        )
        assert isinstance(risk, RiskAssessmentOutput)
        self._persist_agent("risk_advisor", risk.model_dump(mode="json"))

        final = self._lf_stage(
            lf,
            "senior_trader",
            lambda: self._senior.invoke(
                {"research": research, "risk": risk, "portfolio": portfolio}
            ),
            lambda r: r.model_dump(mode="json"),
        )
        assert isinstance(final, FinalTradingDecision)
        self._persist_decision(final.model_dump(mode="json"))
        logger.info("Orchestrator run complete decision=%s", final.decision)
        return OrchestratorTrace(research=research, risk=risk, final=final)

    async def _run_stages_async(
        self,
        portfolio: PortfolioState,
        symbol: str,
        lf: Any | None,
    ) -> OrchestratorTrace:
        research = await self._alf_stage(
            lf,
            "market_researcher",
            lambda: aresearch(symbol, portfolio),
            lambda r: r.model_dump(mode="json"),
        )
        assert isinstance(research, MarketResearchOutput)
        self._persist_agent("market_researcher", research.model_dump(mode="json"))

        risk = await self._alf_stage(
            lf,
            "risk_advisor",
            lambda: arisk_assess(research, portfolio),
            lambda r: r.model_dump(mode="json"),
        )
        assert isinstance(risk, RiskAssessmentOutput)
        self._persist_agent("risk_advisor", risk.model_dump(mode="json"))

        final = await self._alf_stage(
            lf,
            "senior_trader",
            lambda: senior_adecide(research, risk, portfolio),
            lambda r: r.model_dump(mode="json"),
        )
        assert isinstance(final, FinalTradingDecision)
        self._persist_decision(final.model_dump(mode="json"))
        logger.info("Orchestrator async run complete decision=%s", final.decision)
        return OrchestratorTrace(research=research, risk=risk, final=final)

    def run_with_trace(self, portfolio: PortfolioState) -> OrchestratorTrace:
        """Synchronous pipeline; returns full structured trace."""
        from config.langfuse_tracing import flush_langfuse, get_langfuse_client

        symbol = portfolio.symbol
        logger.info("Orchestrator run start symbol=%s", symbol)
        lf = get_langfuse_client()
        try:
            if lf is None:
                return self._run_stages_sync(portfolio, symbol, lf=None)
            meta = self._langfuse_run_metadata(portfolio)
            with lf.start_as_current_observation(
                as_type="span",
                name="trading_decide",
                input=portfolio.model_dump(mode="json"),
                metadata=meta,
            ) as root:
                trace = self._run_stages_sync(portfolio, symbol, lf=lf)
                root.update(output=trace.final.model_dump(mode="json"))
                return trace
        finally:
            flush_langfuse(lf)

    def run(self, portfolio: PortfolioState) -> FinalTradingDecision:
        """Synchronous pipeline."""
        return self.run_with_trace(portfolio).final

    async def arun_with_trace(self, portfolio: PortfolioState) -> OrchestratorTrace:
        """Async pipeline; returns full structured trace."""
        from config.langfuse_tracing import flush_langfuse, get_langfuse_client

        symbol = portfolio.symbol
        logger.info("Orchestrator async run start symbol=%s", symbol)
        lf = get_langfuse_client()
        try:
            if lf is None:
                return await self._run_stages_async(portfolio, symbol, lf=None)
            meta = self._langfuse_run_metadata(portfolio)
            with lf.start_as_current_observation(
                as_type="span",
                name="trading_decide",
                input=portfolio.model_dump(mode="json"),
                metadata=meta,
            ) as root:
                trace = await self._run_stages_async(portfolio, symbol, lf=lf)
                root.update(output=trace.final.model_dump(mode="json"))
                return trace
        finally:
            flush_langfuse(lf)

    async def arun(self, portfolio: PortfolioState) -> FinalTradingDecision:
        """Async pipeline (parallelizable per-stage in future)."""
        trace = await self.arun_with_trace(portfolio)
        return trace.final

    def _persist_agent(self, agent: str, record: dict[str, Any]) -> None:
        try:
            self._memory.append_agent_output(agent, self._tag(record))
        except Exception as exc:  # pragma: no cover - memory must not break flow
            logger.warning("Memory append_agent_output failed: %s", exc)

    def _persist_decision(self, record: dict[str, Any]) -> None:
        try:
            self._memory.append_decision(self._tag(record))
        except Exception as exc:  # pragma: no cover
            logger.warning("Memory append_decision failed: %s", exc)

    def record_trade(self, trade: dict[str, Any]) -> None:
        """Optional helper for execution layer callbacks."""
        try:
            self._memory.append_trade(self._tag(trade))
        except Exception as exc:  # pragma: no cover
            logger.warning("Memory append_trade failed: %s", exc)
