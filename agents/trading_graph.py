"""LangGraph: Coordinator → conditional Research / Risk → Senior."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any, Literal, TypedDict

from langchain_core.runnables import Runnable
from langgraph.graph import END, START, StateGraph

from agents.coordinator import (
    acoordinate,
    build_reject_decision,
    stub_market_research,
    stub_risk_assessment,
    stub_senior_decision,
)
from agents.market_researcher import aresearch
from agents.risk_advisor import arisk_assess
from agents.senior_trader import adecide as senior_adecide
from schemas.agent.outputs import (
    CoordinatorOutput,
    FinalTradingDecision,
    MarketResearchOutput,
    OrchestratorTrace,
    PortfolioState,
    RiskAssessmentOutput,
)

logger = logging.getLogger(__name__)

RouteAfterCoordinator = Literal[
    "coordinator_reject",
    "market_researcher",
    "research_stub",
]
RouteAfterResearch = Literal["risk_advisor", "risk_stub"]
RouteAfterRisk = Literal["senior_trader", "senior_stub"]


class TradingGraphState(TypedDict):
    """State passed between graph nodes."""

    portfolio: PortfolioState
    coordinator: CoordinatorOutput | None
    research: MarketResearchOutput | None
    risk: RiskAssessmentOutput | None
    final: FinalTradingDecision | None


def state_to_trace(state: TradingGraphState) -> OrchestratorTrace:
    coordinator = state.get("coordinator")
    research = state.get("research")
    risk = state.get("risk")
    final = state.get("final")
    if coordinator is None or research is None or risk is None or final is None:
        raise RuntimeError("Trading graph finished with incomplete state")
    return OrchestratorTrace(
        coordinator=coordinator,
        research=research,
        risk=risk,
        final=final,
    )


def _route_after_coordinator(state: TradingGraphState) -> RouteAfterCoordinator:
    coordinator = state.get("coordinator")
    if coordinator is None:
        raise RuntimeError("coordinator node did not run")
    if not coordinator.valid:
        return "coordinator_reject"
    if coordinator.run_market_researcher:
        return "market_researcher"
    if coordinator.run_risk_advisor:
        return "research_stub"
    return "coordinator_reject"


def _route_after_research_ready(state: TradingGraphState) -> RouteAfterResearch:
    coordinator = state.get("coordinator")
    if coordinator is None:
        raise RuntimeError("coordinator missing after research")
    if coordinator.run_risk_advisor:
        return "risk_advisor"
    return "risk_stub"


def _route_after_risk(state: TradingGraphState) -> RouteAfterRisk:
    coordinator = state.get("coordinator")
    if coordinator is None:
        raise RuntimeError("coordinator missing after risk")
    if coordinator.run_senior_trader:
        return "senior_trader"
    return "senior_stub"


def _apply_normalized_symbol(
    portfolio: PortfolioState,
    coordinator: CoordinatorOutput,
) -> PortfolioState:
    if coordinator.normalized_symbol and coordinator.normalized_symbol != portfolio.symbol:
        return portfolio.model_copy(update={"symbol": coordinator.normalized_symbol})
    return portfolio


def _compile_coordinator_graph(
    coordinator: Callable[[TradingGraphState], dict[str, Any]],
    coordinator_reject: Callable[[TradingGraphState], dict[str, Any]],
    research_stub: Callable[[TradingGraphState], dict[str, Any]],
    risk_stub: Callable[[TradingGraphState], dict[str, Any]],
    market_researcher: Callable[[TradingGraphState], dict[str, Any]],
    risk_advisor: Callable[[TradingGraphState], dict[str, Any]],
    senior_trader: Callable[[TradingGraphState], dict[str, Any]],
    senior_stub: Callable[[TradingGraphState], dict[str, Any]],
) -> Any:
    builder = StateGraph(TradingGraphState)
    builder.add_node("coordinator", coordinator)
    builder.add_node("coordinator_reject", coordinator_reject)
    builder.add_node("research_stub", research_stub)
    builder.add_node("risk_stub", risk_stub)
    builder.add_node("market_researcher", market_researcher)
    builder.add_node("risk_advisor", risk_advisor)
    builder.add_node("senior_trader", senior_trader)
    builder.add_node("senior_stub", senior_stub)

    builder.add_edge(START, "coordinator")
    builder.add_conditional_edges(
        "coordinator",
        _route_after_coordinator,
        {
            "coordinator_reject": "coordinator_reject",
            "market_researcher": "market_researcher",
            "research_stub": "research_stub",
        },
    )
    builder.add_edge("coordinator_reject", END)
    builder.add_conditional_edges(
        "market_researcher",
        _route_after_research_ready,
        {"risk_advisor": "risk_advisor", "risk_stub": "risk_stub"},
    )
    builder.add_edge("research_stub", "risk_advisor")
    builder.add_conditional_edges(
        "risk_advisor",
        _route_after_risk,
        {"senior_trader": "senior_trader", "senior_stub": "senior_stub"},
    )
    builder.add_conditional_edges(
        "risk_stub",
        _route_after_risk,
        {"senior_trader": "senior_trader", "senior_stub": "senior_stub"},
    )
    builder.add_edge("senior_trader", END)
    builder.add_edge("senior_stub", END)
    return builder.compile()


def build_sync_trading_graph(
    coordinator: Runnable[dict[str, Any], CoordinatorOutput],
    research: Runnable[dict[str, Any], MarketResearchOutput],
    risk: Runnable[dict[str, Any], RiskAssessmentOutput],
    senior: Runnable[dict[str, Any], FinalTradingDecision],
) -> Any:
    """Compile synchronous graph with coordinator routing."""

    def run_coordinator(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        out = coordinator.invoke({"portfolio": portfolio})
        portfolio = _apply_normalized_symbol(portfolio, out)
        return {"coordinator": out, "portfolio": portfolio}

    def run_coordinator_reject(state: TradingGraphState) -> dict[str, Any]:
        coord = state["coordinator"]
        portfolio = state["portfolio"]
        if coord is None:
            raise RuntimeError("coordinator_reject requires coordinator")
        return {
            "research": stub_market_research(portfolio),
            "risk": stub_risk_assessment(portfolio),
            "final": build_reject_decision(portfolio, coord),
        }

    def run_research_stub(state: TradingGraphState) -> dict[str, Any]:
        return {"research": stub_market_research(state["portfolio"])}

    def run_risk_stub(state: TradingGraphState) -> dict[str, Any]:
        return {"risk": stub_risk_assessment(state["portfolio"])}

    def run_market_researcher(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        out = research.invoke({"symbol": portfolio.symbol, "portfolio": portfolio})
        return {"research": out}

    def run_risk_advisor(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        research_out = state["research"]
        if research_out is None:
            raise RuntimeError("risk_advisor requires research")
        out = risk.invoke({"research": research_out, "portfolio": portfolio})
        return {"risk": out}

    def run_senior_trader(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        research_out = state["research"]
        risk_out = state["risk"]
        if research_out is None or risk_out is None:
            raise RuntimeError("senior_trader requires research and risk")
        out = senior.invoke(
            {"research": research_out, "risk": risk_out, "portfolio": portfolio}
        )
        return {"final": out}

    def run_senior_stub(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        research_out = state["research"]
        risk_out = state["risk"]
        coord = state["coordinator"]
        if research_out is None or risk_out is None or coord is None:
            raise RuntimeError("senior_stub requires research, risk, and coordinator")
        return {
            "final": stub_senior_decision(portfolio, research_out, risk_out, coord),
        }

    return _compile_coordinator_graph(
        run_coordinator,
        run_coordinator_reject,
        run_research_stub,
        run_risk_stub,
        run_market_researcher,
        run_risk_advisor,
        run_senior_trader,
        run_senior_stub,
    )


def build_sync_trading_graph_from_stage_fns(
    coordinator: Callable[[TradingGraphState], CoordinatorOutput],
    market_researcher: Callable[[TradingGraphState], MarketResearchOutput],
    risk_advisor: Callable[[TradingGraphState], RiskAssessmentOutput],
    senior_trader: Callable[[TradingGraphState], FinalTradingDecision],
) -> Any:
    """Sync graph with Langfuse-wrapped stage callables."""

    def run_coordinator(state: TradingGraphState) -> dict[str, Any]:
        out = coordinator(state)
        portfolio = _apply_normalized_symbol(state["portfolio"], out)
        return {"coordinator": out, "portfolio": portfolio}

    def run_coordinator_reject(state: TradingGraphState) -> dict[str, Any]:
        coord = state["coordinator"]
        portfolio = state["portfolio"]
        if coord is None:
            raise RuntimeError("coordinator_reject requires coordinator")
        return {
            "research": stub_market_research(portfolio),
            "risk": stub_risk_assessment(portfolio),
            "final": build_reject_decision(portfolio, coord),
        }

    def run_research_stub(state: TradingGraphState) -> dict[str, Any]:
        return {"research": stub_market_research(state["portfolio"])}

    def run_risk_stub(state: TradingGraphState) -> dict[str, Any]:
        return {"risk": stub_risk_assessment(state["portfolio"])}

    def mr(state: TradingGraphState) -> dict[str, Any]:
        return {"research": market_researcher(state)}

    def ra(state: TradingGraphState) -> dict[str, Any]:
        return {"risk": risk_advisor(state)}

    def st(state: TradingGraphState) -> dict[str, Any]:
        return {"final": senior_trader(state)}

    def ss(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        research_out = state["research"]
        risk_out = state["risk"]
        coord = state["coordinator"]
        if research_out is None or risk_out is None or coord is None:
            raise RuntimeError("senior_stub requires research, risk, and coordinator")
        return {
            "final": stub_senior_decision(portfolio, research_out, risk_out, coord),
        }

    return _compile_coordinator_graph(
        run_coordinator,
        run_coordinator_reject,
        run_research_stub,
        run_risk_stub,
        mr,
        ra,
        st,
        ss,
    )


def _compile_coordinator_async_graph(
    coordinator: Callable[[TradingGraphState], Awaitable[dict[str, Any]]],
    coordinator_reject: Callable[[TradingGraphState], Awaitable[dict[str, Any]]],
    research_stub: Callable[[TradingGraphState], Awaitable[dict[str, Any]]],
    risk_stub: Callable[[TradingGraphState], Awaitable[dict[str, Any]]],
    market_researcher: Callable[[TradingGraphState], Awaitable[dict[str, Any]]],
    risk_advisor: Callable[[TradingGraphState], Awaitable[dict[str, Any]]],
    senior_trader: Callable[[TradingGraphState], Awaitable[dict[str, Any]]],
    senior_stub: Callable[[TradingGraphState], Awaitable[dict[str, Any]]],
) -> Any:
    builder = StateGraph(TradingGraphState)
    builder.add_node("coordinator", coordinator)
    builder.add_node("coordinator_reject", coordinator_reject)
    builder.add_node("research_stub", research_stub)
    builder.add_node("risk_stub", risk_stub)
    builder.add_node("market_researcher", market_researcher)
    builder.add_node("risk_advisor", risk_advisor)
    builder.add_node("senior_trader", senior_trader)
    builder.add_node("senior_stub", senior_stub)

    builder.add_edge(START, "coordinator")
    builder.add_conditional_edges(
        "coordinator",
        _route_after_coordinator,
        {
            "coordinator_reject": "coordinator_reject",
            "market_researcher": "market_researcher",
            "research_stub": "research_stub",
        },
    )
    builder.add_edge("coordinator_reject", END)
    builder.add_conditional_edges(
        "market_researcher",
        _route_after_research_ready,
        {"risk_advisor": "risk_advisor", "risk_stub": "risk_stub"},
    )
    builder.add_edge("research_stub", "risk_advisor")
    builder.add_conditional_edges(
        "risk_advisor",
        _route_after_risk,
        {"senior_trader": "senior_trader", "senior_stub": "senior_stub"},
    )
    builder.add_conditional_edges(
        "risk_stub",
        _route_after_risk,
        {"senior_trader": "senior_trader", "senior_stub": "senior_stub"},
    )
    builder.add_edge("senior_trader", END)
    builder.add_edge("senior_stub", END)
    return builder.compile()


def build_async_trading_graph() -> Any:
    """Compile async graph using async agent entrypoints."""

    async def run_coordinator(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        out = await acoordinate(portfolio)
        portfolio = _apply_normalized_symbol(portfolio, out)
        return {"coordinator": out, "portfolio": portfolio}

    async def run_coordinator_reject(state: TradingGraphState) -> dict[str, Any]:
        coord = state["coordinator"]
        portfolio = state["portfolio"]
        if coord is None:
            raise RuntimeError("coordinator_reject requires coordinator")
        return {
            "research": stub_market_research(portfolio),
            "risk": stub_risk_assessment(portfolio),
            "final": build_reject_decision(portfolio, coord),
        }

    async def run_research_stub(state: TradingGraphState) -> dict[str, Any]:
        return {"research": stub_market_research(state["portfolio"])}

    async def run_risk_stub(state: TradingGraphState) -> dict[str, Any]:
        return {"risk": stub_risk_assessment(state["portfolio"])}

    async def run_market_researcher(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        out = await aresearch(portfolio.symbol, portfolio)
        return {"research": out}

    async def run_risk_advisor(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        research_out = state["research"]
        if research_out is None:
            raise RuntimeError("risk_advisor requires research")
        out = await arisk_assess(research_out, portfolio)
        return {"risk": out}

    async def run_senior_trader(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        research_out = state["research"]
        risk_out = state["risk"]
        if research_out is None or risk_out is None:
            raise RuntimeError("senior_trader requires research and risk")
        out = await senior_adecide(research_out, risk_out, portfolio)
        return {"final": out}

    async def run_senior_stub(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        research_out = state["research"]
        risk_out = state["risk"]
        coord = state["coordinator"]
        if research_out is None or risk_out is None or coord is None:
            raise RuntimeError("senior_stub requires research, risk, and coordinator")
        return {
            "final": stub_senior_decision(portfolio, research_out, risk_out, coord),
        }

    return _compile_coordinator_async_graph(
        run_coordinator,
        run_coordinator_reject,
        run_research_stub,
        run_risk_stub,
        run_market_researcher,
        run_risk_advisor,
        run_senior_trader,
        run_senior_stub,
    )


def build_async_trading_graph_from_stage_fns(
    coordinator: Callable[[TradingGraphState], Awaitable[CoordinatorOutput]],
    market_researcher: Callable[[TradingGraphState], Awaitable[MarketResearchOutput]],
    risk_advisor: Callable[[TradingGraphState], Awaitable[RiskAssessmentOutput]],
    senior_trader: Callable[[TradingGraphState], Awaitable[FinalTradingDecision]],
) -> Any:
    async def run_coordinator(state: TradingGraphState) -> dict[str, Any]:
        out = await coordinator(state)
        portfolio = _apply_normalized_symbol(state["portfolio"], out)
        return {"coordinator": out, "portfolio": portfolio}

    async def run_coordinator_reject(state: TradingGraphState) -> dict[str, Any]:
        coord = state["coordinator"]
        portfolio = state["portfolio"]
        if coord is None:
            raise RuntimeError("coordinator_reject requires coordinator")
        return {
            "research": stub_market_research(portfolio),
            "risk": stub_risk_assessment(portfolio),
            "final": build_reject_decision(portfolio, coord),
        }

    async def run_research_stub(state: TradingGraphState) -> dict[str, Any]:
        return {"research": stub_market_research(state["portfolio"])}

    async def run_risk_stub(state: TradingGraphState) -> dict[str, Any]:
        return {"risk": stub_risk_assessment(state["portfolio"])}

    async def mr(state: TradingGraphState) -> dict[str, Any]:
        return {"research": await market_researcher(state)}

    async def ra(state: TradingGraphState) -> dict[str, Any]:
        return {"risk": await risk_advisor(state)}

    async def st(state: TradingGraphState) -> dict[str, Any]:
        return {"final": await senior_trader(state)}

    async def ss(state: TradingGraphState) -> dict[str, Any]:
        portfolio = state["portfolio"]
        research_out = state["research"]
        risk_out = state["risk"]
        coord = state["coordinator"]
        if research_out is None or risk_out is None or coord is None:
            raise RuntimeError("senior_stub requires research, risk, and coordinator")
        return {
            "final": stub_senior_decision(portfolio, research_out, risk_out, coord),
        }

    return _compile_coordinator_async_graph(
        run_coordinator,
        run_coordinator_reject,
        run_research_stub,
        run_risk_stub,
        mr,
        ra,
        st,
        ss,
    )


def initial_state(portfolio: PortfolioState) -> TradingGraphState:
    return {
        "portfolio": portfolio,
        "coordinator": None,
        "research": None,
        "risk": None,
        "final": None,
    }


def merge_graph_update(state: TradingGraphState, delta: dict[str, Any]) -> TradingGraphState:
    """Apply a LangGraph ``updates`` chunk to accumulated state."""
    merged: TradingGraphState = {
        "portfolio": state["portfolio"],
        "coordinator": state.get("coordinator"),
        "research": state.get("research"),
        "risk": state.get("risk"),
        "final": state.get("final"),
    }
    if "portfolio" in delta:
        merged["portfolio"] = delta["portfolio"]
    if "coordinator" in delta:
        merged["coordinator"] = delta["coordinator"]
    if "research" in delta:
        merged["research"] = delta["research"]
    if "risk" in delta:
        merged["risk"] = delta["risk"]
    if "final" in delta:
        merged["final"] = delta["final"]
    return merged


def serialize_graph_delta(delta: dict[str, Any]) -> dict[str, Any]:
    """JSON-ready dict from a node update (Pydantic values → dict)."""
    out: dict[str, Any] = {}
    for key, value in delta.items():
        if hasattr(value, "model_dump"):
            out[key] = value.model_dump(mode="json")
        else:
            out[key] = value
    return out
