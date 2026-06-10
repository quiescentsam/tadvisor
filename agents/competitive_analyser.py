"""Competitive Analyser: peer performance over recent hours and days."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnableLambda

from agents.llm_factory import ainvoke_with_retry, invoke_with_retry, structured_runnable
from agents.prompt_loader import chat_messages_for_agent
from config.settings import get_settings
from schemas.agent.outputs import (
    CompetitiveAnalysisOutput,
    MarketResearchOutput,
    PortfolioState,
)
from tools.competitor_analysis import competitor_analysis_tool
from tools.internet_search import internet_search_json_for_agent
from tools.maverick_context import maverick_mcp_json_for_agent

logger = logging.getLogger(__name__)


def _gather_tool_payload(symbol: str) -> dict[str, Any]:
    return competitor_analysis_tool.invoke({"symbol": symbol})


def _trend_from_change(pct: float) -> Literal["bullish", "bearish", "neutral"]:
    if pct > 0.35:
        return "bullish"
    if pct < -0.35:
        return "bearish"
    return "neutral"


def _pressure(
    rel_hours: float,
    rel_days: float,
) -> Literal["low", "moderate", "high"]:
    stress = max(-rel_hours, -rel_days)
    if stress > 1.0:
        return "high"
    if stress > 0.25:
        return "moderate"
    return "low"


def stub_competitive_analysis(
    portfolio: PortfolioState,
    research: MarketResearchOutput | None = None,
) -> CompetitiveAnalysisOutput:
    """Neutral competitive placeholder when the agent is skipped."""
    symbol = (portfolio.symbol or "UNKNOWN").strip().upper()
    return CompetitiveAnalysisOutput(
        symbol=symbol,
        competitors=[],
        hours_trend="neutral",
        days_trend="neutral",
        target_hours_change_pct=0.0,
        target_days_change_pct=0.0,
        peer_hours_change_pct={},
        peer_days_change_pct={},
        relative_strength_hours=0.0,
        relative_strength_days=0.0,
        competitive_pressure="low",
        notes="Stub competitive analysis: agent skipped for this turn.",
    )


def _mock_from_tools(
    symbol: str,
    tools: dict[str, Any],
    research: MarketResearchOutput | None = None,
) -> CompetitiveAnalysisOutput:
    target = tools["target"]
    peers = tools.get("peers") or []
    peer_hours = {row["symbol"]: float(row["hours_change_pct"]) for row in peers}
    peer_days = {row["symbol"]: float(row["days_change_pct"]) for row in peers}
    target_h = float(target["hours_change_pct"])
    target_d = float(target["days_change_pct"])
    avg_h = sum(peer_hours.values()) / len(peer_hours) if peer_hours else 0.0
    avg_d = sum(peer_days.values()) / len(peer_days) if peer_days else 0.0
    rel_h = round(target_h - avg_h, 4)
    rel_d = round(target_d - avg_d, 4)
    pressure = _pressure(rel_h, rel_d)
    notes = (
        f"Mock competitive scan: target {target_h:+.2f}% (hours) / {target_d:+.2f}% (days) "
        f"vs peer avg {avg_h:+.2f}% / {avg_d:+.2f}%; pressure={pressure}."
    )
    if research is not None:
        notes += f" Research trend={research.trend}, sentiment={research.sentiment_score:.2f}."
    return CompetitiveAnalysisOutput(
        symbol=symbol.upper(),
        competitors=list(tools.get("competitors") or []),
        hours_trend=_trend_from_change(target_h),
        days_trend=_trend_from_change(target_d),
        target_hours_change_pct=target_h,
        target_days_change_pct=target_d,
        peer_hours_change_pct=peer_hours,
        peer_days_change_pct=peer_days,
        relative_strength_hours=rel_h,
        relative_strength_days=rel_d,
        competitive_pressure=pressure,
        notes=notes,
    )


def _llm_chain() -> Runnable[dict[str, Any], CompetitiveAnalysisOutput]:
    messages = chat_messages_for_agent("competitive_analyser")
    prompt = ChatPromptTemplate.from_messages(messages)
    return prompt | structured_runnable(CompetitiveAnalysisOutput)


def build_competitive_analyser_runnable() -> Runnable[dict[str, Any], CompetitiveAnalysisOutput]:
    """
    Input: { "symbol": str, "portfolio"?: PortfolioState, "research"?: MarketResearchOutput }
    """

    def branch(inputs: dict[str, Any]) -> CompetitiveAnalysisOutput:
        symbol = inputs["symbol"]
        research = inputs.get("research")
        tools = _gather_tool_payload(symbol)
        settings = get_settings()
        if settings.mock_llm:
            logger.info("CompetitiveAnalyser mock path symbol=%s", symbol)
            return _mock_from_tools(symbol, tools, research)
        research_json = json.dumps(
            research.model_dump(mode="json") if research else {},
            indent=2,
        )
        tool_json = json.dumps(tools, indent=2)
        search_json = internet_search_json_for_agent("competitive_analyser", symbol)
        maverick_mcp_json = maverick_mcp_json_for_agent("competitive_analyser", symbol)
        chain = _llm_chain()
        return invoke_with_retry(
            chain,
            {
                "symbol": symbol,
                "research_json": research_json,
                "tool_json": tool_json,
                "search_json": search_json,
                "maverick_mcp_json": maverick_mcp_json,
            },
        )

    return RunnableLambda(branch)


async def acompetitive_analyse(
    symbol: str,
    portfolio: PortfolioState | None = None,
    research: MarketResearchOutput | None = None,
) -> CompetitiveAnalysisOutput:
    tools = _gather_tool_payload(symbol)
    settings = get_settings()
    if settings.mock_llm:
        logger.info("CompetitiveAnalyser async mock symbol=%s", symbol)
        return _mock_from_tools(symbol, tools, research)
    research_json = json.dumps(
        research.model_dump(mode="json") if research else {},
        indent=2,
    )
    tool_json = json.dumps(tools, indent=2)
    search_json = internet_search_json_for_agent("competitive_analyser", symbol)
    maverick_mcp_json = maverick_mcp_json_for_agent("competitive_analyser", symbol)
    chain = _llm_chain()
    return await ainvoke_with_retry(
        chain,
        {
            "symbol": symbol,
            "research_json": research_json,
            "tool_json": tool_json,
            "search_json": search_json,
            "maverick_mcp_json": maverick_mcp_json,
        },
    )
