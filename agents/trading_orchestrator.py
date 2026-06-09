"""Sequential orchestration: Research → Risk → Senior Trader (LangGraph linear graph)."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import nullcontext
from typing import Any, Awaitable, Callable, TypeVar

from agents.coordinator import acoordinate, build_coordinator_runnable
from agents.market_researcher import aresearch, build_market_researcher_runnable
from agents.risk_advisor import arisk_assess, build_risk_advisor_runnable
from agents.senior_trader import adecide as senior_adecide
from agents.senior_trader import build_senior_trader_runnable
from agents.memory.store import MemoryStore, get_memory_store
from agents.trading_graph import (
    TradingGraphState,
    build_async_trading_graph,
    build_async_trading_graph_from_stage_fns,
    build_sync_trading_graph,
    build_sync_trading_graph_from_stage_fns,
    initial_state,
    merge_graph_update,
    serialize_graph_delta,
    state_to_trace,
)
from schemas.agent.outputs import (
    CoordinatorOutput,
    DecideStreamEvent,
    DecideStreamStage,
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
        self._coordinator = build_coordinator_runnable()
        self._research = build_market_researcher_runnable()
        self._risk = build_risk_advisor_runnable()
        self._senior = build_senior_trader_runnable()
        self._sync_graph = build_sync_trading_graph(
            self._coordinator,
            self._research,
            self._risk,
            self._senior,
        )
        self._async_graph = build_async_trading_graph()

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
        *,
        input: dict[str, Any] | None = None,
    ) -> T:
        if lf is None:
            out = fn()
            return out
        obs_kwargs: dict[str, Any] = {"as_type": "span", "name": name}
        if input is not None:
            obs_kwargs["input"] = input
        with lf.start_as_current_observation(**obs_kwargs) as sp:
            out = fn()
            sp.update(output=output_fn(out))
            return out

    async def _alf_stage(
        self,
        lf: Any | None,
        name: str,
        fn: Callable[[], Awaitable[T]],
        output_fn: Callable[[T], dict[str, Any]],
        *,
        input: dict[str, Any] | None = None,
    ) -> T:
        if lf is None:
            out = await fn()
            return out
        obs_kwargs: dict[str, Any] = {"as_type": "span", "name": name}
        if input is not None:
            obs_kwargs["input"] = input
        with lf.start_as_current_observation(**obs_kwargs) as sp:
            out = await fn()
            sp.update(output=output_fn(out))
            return out

    @staticmethod
    def _senior_trader_trace_input(
        research: MarketResearchOutput,
        risk: RiskAssessmentOutput,
        portfolio: PortfolioState,
    ) -> dict[str, Any]:
        competitive = research.competitive
        return {
            "research": research.model_dump(mode="json"),
            "competitive": competitive.model_dump(mode="json") if competitive else {},
            "risk": risk.model_dump(mode="json"),
            "portfolio": portfolio.model_dump(mode="json"),
        }

    def _persist_trace(self, trace: OrchestratorTrace) -> None:
        self._persist_agent("coordinator", trace.coordinator.model_dump(mode="json"))
        self._persist_agent("market_researcher", trace.research.model_dump(mode="json"))
        if trace.research.competitive is not None:
            self._persist_agent(
                "competitive_analyser",
                trace.research.competitive.model_dump(mode="json"),
            )
        self._persist_agent("risk_advisor", trace.risk.model_dump(mode="json"))
        self._persist_decision(trace.final.model_dump(mode="json"))

    def _run_stages_sync(
        self,
        portfolio: PortfolioState,
        lf: Any | None,
    ) -> OrchestratorTrace:
        if lf is None:
            out_state = self._sync_graph.invoke(initial_state(portfolio))
        else:
            graph = build_sync_trading_graph_from_stage_fns(
                lambda st: self._stage_coordinator_sync(st, lf),
                lambda st: self._stage_market_researcher_sync(st, lf),
                lambda st: self._stage_risk_advisor_sync(st, lf),
                lambda st: self._stage_senior_trader_sync(st, lf),
            )
            out_state = graph.invoke(initial_state(portfolio))
        trace = state_to_trace(out_state)
        self._persist_trace(trace)
        logger.info("Orchestrator run complete decision=%s", trace.final.decision)
        return trace

    async def _run_stages_async(
        self,
        portfolio: PortfolioState,
        lf: Any | None,
    ) -> OrchestratorTrace:
        if lf is None:
            out_state = await self._async_graph.ainvoke(initial_state(portfolio))
        else:
            graph = build_async_trading_graph_from_stage_fns(
                lambda st: self._stage_coordinator_async(st, lf),
                lambda st: self._stage_market_researcher_async(st, lf),
                lambda st: self._stage_risk_advisor_async(st, lf),
                lambda st: self._stage_senior_trader_async(st, lf),
            )
            out_state = await graph.ainvoke(initial_state(portfolio))
        trace = state_to_trace(out_state)
        self._persist_trace(trace)
        logger.info("Orchestrator async run complete decision=%s", trace.final.decision)
        return trace

    def _stage_coordinator_sync(
        self, state: TradingGraphState, lf: Any | None
    ) -> CoordinatorOutput:
        portfolio = state["portfolio"]
        return self._lf_stage(
            lf,
            "coordinator",
            lambda: self._coordinator.invoke({"portfolio": portfolio}),
            lambda r: r.model_dump(mode="json"),
            input={"portfolio": portfolio.model_dump(mode="json")},
        )

    def _stage_market_researcher_sync(
        self, state: TradingGraphState, lf: Any | None
    ) -> MarketResearchOutput:
        portfolio = state["portfolio"]
        return self._lf_stage(
            lf,
            "market_researcher",
            lambda: self._research.invoke(
                {"symbol": portfolio.symbol, "portfolio": portfolio}
            ),
            lambda r: r.model_dump(mode="json"),
            input={
                "symbol": portfolio.symbol,
                "portfolio": portfolio.model_dump(mode="json"),
            },
        )

    def _stage_risk_advisor_sync(
        self, state: TradingGraphState, lf: Any | None
    ) -> RiskAssessmentOutput:
        portfolio = state["portfolio"]
        research = state["research"]
        if research is None:
            raise RuntimeError("risk_advisor requires research")
        return self._lf_stage(
            lf,
            "risk_advisor",
            lambda: self._risk.invoke({"research": research, "portfolio": portfolio}),
            lambda r: r.model_dump(mode="json"),
            input={
                "research": research.model_dump(mode="json"),
                "portfolio": portfolio.model_dump(mode="json"),
            },
        )

    def _stage_senior_trader_sync(
        self, state: TradingGraphState, lf: Any | None
    ) -> FinalTradingDecision:
        portfolio = state["portfolio"]
        research = state["research"]
        risk = state["risk"]
        if research is None or risk is None:
            raise RuntimeError("senior_trader requires research and risk")
        return self._lf_stage(
            lf,
            "senior_trader",
            lambda: self._senior.invoke(
                {"research": research, "risk": risk, "portfolio": portfolio}
            ),
            lambda r: r.model_dump(mode="json"),
            input=self._senior_trader_trace_input(research, risk, portfolio),
        )

    async def _stage_coordinator_async(
        self, state: TradingGraphState, lf: Any | None
    ) -> CoordinatorOutput:
        portfolio = state["portfolio"]
        return await self._alf_stage(
            lf,
            "coordinator",
            lambda: acoordinate(portfolio),
            lambda r: r.model_dump(mode="json"),
            input={"portfolio": portfolio.model_dump(mode="json")},
        )

    async def _stage_market_researcher_async(
        self, state: TradingGraphState, lf: Any | None
    ) -> MarketResearchOutput:
        portfolio = state["portfolio"]
        return await self._alf_stage(
            lf,
            "market_researcher",
            lambda: aresearch(portfolio.symbol, portfolio),
            lambda r: r.model_dump(mode="json"),
            input={
                "symbol": portfolio.symbol,
                "portfolio": portfolio.model_dump(mode="json"),
            },
        )

    async def _stage_risk_advisor_async(
        self, state: TradingGraphState, lf: Any | None
    ) -> RiskAssessmentOutput:
        portfolio = state["portfolio"]
        research = state["research"]
        if research is None:
            raise RuntimeError("risk_advisor requires research")
        return await self._alf_stage(
            lf,
            "risk_advisor",
            lambda: arisk_assess(research, portfolio),
            lambda r: r.model_dump(mode="json"),
            input={
                "research": research.model_dump(mode="json"),
                "portfolio": portfolio.model_dump(mode="json"),
            },
        )

    async def _stage_senior_trader_async(
        self, state: TradingGraphState, lf: Any | None
    ) -> FinalTradingDecision:
        portfolio = state["portfolio"]
        research = state["research"]
        risk = state["risk"]
        if research is None or risk is None:
            raise RuntimeError("senior_trader requires research and risk")
        return await self._alf_stage(
            lf,
            "senior_trader",
            lambda: senior_adecide(research, risk, portfolio),
            lambda r: r.model_dump(mode="json"),
            input=self._senior_trader_trace_input(research, risk, portfolio),
        )

    def run_with_trace(self, portfolio: PortfolioState) -> OrchestratorTrace:
        """Synchronous pipeline; returns full structured trace."""
        from config.langfuse_tracing import flush_langfuse, get_langfuse_client

        symbol = portfolio.symbol
        logger.info("Orchestrator run start symbol=%s", symbol)
        lf = get_langfuse_client()
        try:
            if lf is None:
                return self._run_stages_sync(portfolio, lf=None)
            meta = self._langfuse_run_metadata(portfolio)
            with lf.start_as_current_observation(
                as_type="span",
                name="trading_decide",
                input=portfolio.model_dump(mode="json"),
                metadata=meta,
            ) as root:
                trace = self._run_stages_sync(portfolio, lf=lf)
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
                return await self._run_stages_async(portfolio, lf=None)
            meta = self._langfuse_run_metadata(portfolio)
            with lf.start_as_current_observation(
                as_type="span",
                name="trading_decide",
                input=portfolio.model_dump(mode="json"),
                metadata=meta,
            ) as root:
                trace = await self._run_stages_async(portfolio, lf=lf)
                root.update(output=trace.final.model_dump(mode="json"))
                return trace
        finally:
            flush_langfuse(lf)

    async def arun(self, portfolio: PortfolioState) -> FinalTradingDecision:
        """Async pipeline."""
        trace = await self.arun_with_trace(portfolio)
        return trace.final

    async def astream_trace(
        self,
        portfolio: PortfolioState,
    ) -> AsyncIterator[DecideStreamEvent]:
        """
        Stream graph node updates (``stream_mode="updates"``), then persist memory.

        Yields one event per completed stage plus a final ``done`` event with the
        full trace. Langfuse spans mirror ``arun_with_trace`` when tracing is enabled.
        """
        from config.langfuse_tracing import flush_langfuse, get_langfuse_client

        symbol = portfolio.symbol
        logger.info("Orchestrator stream start symbol=%s", symbol)
        lf = get_langfuse_client()
        try:
            if lf is None:
                graph = self._async_graph
                root_ctx: Any = nullcontext()
            else:
                graph = build_async_trading_graph_from_stage_fns(
                    lambda st: self._stage_coordinator_async(st, lf),
                    lambda st: self._stage_market_researcher_async(st, lf),
                    lambda st: self._stage_risk_advisor_async(st, lf),
                    lambda st: self._stage_senior_trader_async(st, lf),
                )
                meta = self._langfuse_run_metadata(portfolio)
                root_ctx = lf.start_as_current_observation(
                    as_type="span",
                    name="trading_decide",
                    input=portfolio.model_dump(mode="json"),
                    metadata=meta,
                )

            accumulated = initial_state(portfolio)
            with root_ctx as root:
                async for chunk in graph.astream(
                    initial_state(portfolio),
                    stream_mode="updates",
                ):
                    node, delta = next(iter(chunk.items()))
                    stage = self._stream_stage_name(node)
                    accumulated = merge_graph_update(accumulated, delta)
                    yield DecideStreamEvent(
                        stage=stage, payload=serialize_graph_delta(delta)
                    )
                trace = state_to_trace(accumulated)
                self._persist_trace(trace)
                if root is not None:
                    root.update(output=trace.final.model_dump(mode="json"))
                logger.info(
                    "Orchestrator stream complete decision=%s", trace.final.decision
                )
                yield DecideStreamEvent(
                    stage="done",
                    payload={
                        "coordinator": trace.coordinator.model_dump(mode="json"),
                        "research": trace.research.model_dump(mode="json"),
                        "risk": trace.risk.model_dump(mode="json"),
                        "final": trace.final.model_dump(mode="json"),
                    },
                )
        finally:
            flush_langfuse(lf)

    @staticmethod
    def _stream_stage_name(node: str) -> DecideStreamStage:
        allowed: tuple[DecideStreamStage, ...] = (
            "coordinator",
            "coordinator_reject",
            "research_stub",
            "risk_stub",
            "market_researcher",
            "risk_advisor",
            "senior_trader",
            "senior_stub",
        )
        if node not in allowed:
            raise RuntimeError(f"unexpected graph node in stream: {node}")
        return node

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
