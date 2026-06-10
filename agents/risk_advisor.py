"""Risk Advisor: enforces exposure, vol, and drawdown constraints."""

from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnableLambda

from agents.llm_factory import ainvoke_with_retry, invoke_with_retry, structured_runnable
from agents.prompt_loader import chat_messages_for_agent
from config.settings import get_settings
from schemas.agent.outputs import (
    CompetitiveAnalysisOutput,
    MarketResearchOutput,
    PortfolioState,
    RiskAssessmentOutput,
    RiskFlags,
)
from tools.internet_search import internet_search_json_for_agent
from tools.maverick_context import maverick_mcp_json_for_agent
from tools.risk_calculator import risk_calculator_tool

logger = logging.getLogger(__name__)


def _mock_assess(
    research: MarketResearchOutput,
    portfolio: PortfolioState,
    competitive: CompetitiveAnalysisOutput | None = None,
) -> RiskAssessmentOutput:
    raw = risk_calculator_tool.invoke(
        {
            "symbol": portfolio.symbol,
            "position_quantity": portfolio.position_quantity,
            "equity": portfolio.equity,
        }
    )
    vol = float(raw["volatility_annualized"])
    dd = float(raw["drawdown_proxy"])
    lev = float(raw["leverage_proxy"])
    flags = RiskFlags(
        breach_max_position=lev > portfolio.max_position_fraction * 1.05,
        high_volatility=vol > 0.22,
        elevated_drawdown=dd > 0.03,
    )
    haircut = 1.0
    if flags.high_volatility:
        haircut *= 0.65
    if flags.elevated_drawdown:
        haircut *= 0.7
    if flags.breach_max_position:
        haircut *= 0.5
    if competitive is not None and competitive.competitive_pressure == "high":
        haircut *= 0.75
    max_allowed = min(portfolio.max_position_fraction, portfolio.risk_budget_fraction * 5)
    recommended = min(max_allowed * haircut, portfolio.max_position_fraction)
    safe = not flags.breach_max_position and vol < 0.35 and dd < 0.06
    rationale = (
        f"Vol={vol:.2f}, DD_proxy={dd:.2f}, lev_proxy={lev:.2f}. "
        f"Haircut={haircut:.2f}. MaxAllowed={max_allowed:.2f}."
    )
    if competitive is not None:
        rationale += (
            f" Competitive pressure={competitive.competitive_pressure}, "
            f"rel_strength_days={competitive.relative_strength_days:+.2f}."
        )
    logger.info("RiskAdvisor mock path symbol=%s safe=%s", portfolio.symbol, safe)
    return RiskAssessmentOutput(
        max_allowed_size_fraction=round(max_allowed, 4),
        recommended_size_fraction=round(recommended, 4),
        volatility_estimate=round(vol, 4),
        drawdown_estimate=round(dd, 4),
        flags=flags,
        safe_to_trade=safe,
        rationale=rationale,
    )


def _llm_chain() -> Runnable[dict[str, Any], RiskAssessmentOutput]:
    messages = chat_messages_for_agent("risk_advisor")
    prompt = ChatPromptTemplate.from_messages(messages)
    return prompt | structured_runnable(RiskAssessmentOutput)


def build_risk_advisor_runnable() -> Runnable[dict[str, Any], RiskAssessmentOutput]:
    """Input: research, portfolio, competitive (CompetitiveAnalysisOutput)."""

    def branch(inputs: dict[str, Any]) -> RiskAssessmentOutput:
        research: MarketResearchOutput = inputs["research"]
        portfolio: PortfolioState = inputs["portfolio"]
        competitive = research.competitive
        settings = get_settings()
        if settings.mock_llm:
            return _mock_assess(research, portfolio, competitive)
        research_json = json.dumps(research.model_dump(mode="json"), indent=2)
        competitive_json = json.dumps(
            competitive.model_dump(mode="json") if competitive else {},
            indent=2,
        )
        portfolio_json = json.dumps(portfolio.model_dump(mode="json"), indent=2)
        search_json = internet_search_json_for_agent("risk_advisor", portfolio.symbol)
        maverick_mcp_json = maverick_mcp_json_for_agent("risk_advisor", portfolio.symbol)
        chain = _llm_chain()
        return invoke_with_retry(
            chain,
            {
                "research_json": research_json,
                "competitive_json": competitive_json,
                "portfolio_json": portfolio_json,
                "search_json": search_json,
                "maverick_mcp_json": maverick_mcp_json,
            },
        )

    return RunnableLambda(branch)


async def arisk_assess(
    research: MarketResearchOutput,
    portfolio: PortfolioState,
) -> RiskAssessmentOutput:
    competitive = research.competitive
    settings = get_settings()
    if settings.mock_llm:
        return _mock_assess(research, portfolio, competitive)
    research_json = json.dumps(research.model_dump(mode="json"), indent=2)
    competitive_json = json.dumps(
        competitive.model_dump(mode="json") if competitive else {},
        indent=2,
    )
    portfolio_json = json.dumps(portfolio.model_dump(mode="json"), indent=2)
    search_json = internet_search_json_for_agent("risk_advisor", portfolio.symbol)
    maverick_mcp_json = maverick_mcp_json_for_agent("risk_advisor", portfolio.symbol)
    chain = _llm_chain()
    return await ainvoke_with_retry(
        chain,
        {
            "research_json": research_json,
            "competitive_json": competitive_json,
            "portfolio_json": portfolio_json,
            "search_json": search_json,
            "maverick_mcp_json": maverick_mcp_json,
        },
    )
