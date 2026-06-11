"""Senior Trader: aggregates research + risk into a final trade decision."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnableLambda

from agents.llm_factory import ainvoke_with_retry, invoke_with_retry, structured_runnable
from agents.price_outlook import build_price_outlook
from agents.prompt_loader import chat_messages_for_agent
from config.settings import get_settings
from schemas.agent.outputs import (
    CompetitiveAnalysisOutput,
    FinalTradingDecision,
    MarketResearchOutput,
    PortfolioState,
    RiskAssessmentOutput,
)
from tools.internet_search import internet_search_json_for_agent
from tools.maverick_context import maverick_mcp_json_for_agent

logger = logging.getLogger(__name__)


def _mock_decide(
    research: MarketResearchOutput,
    risk: RiskAssessmentOutput,
    portfolio: PortfolioState,
    competitive: CompetitiveAnalysisOutput | None = None,
) -> FinalTradingDecision:
    market_summary = (
        f"{research.symbol} trend={research.trend}, sentiment={research.sentiment_score:.2f}, "
        f"signals={','.join(research.technical_signals[:3])}"
    )
    if competitive is not None:
        market_summary += (
            f"; competitive pressure={competitive.competitive_pressure}, "
            f"rel_days={competitive.relative_strength_days:+.2f}%"
        )
    risk_summary = (
        f"safe_to_trade={risk.safe_to_trade}, rec_size={risk.recommended_size_fraction:.2f}, "
        f"vol={risk.volatility_estimate:.2f}, flags={risk.flags.model_dump()}"
    )
    decision: Literal["BUY", "SELL", "HOLD"] = "HOLD"
    confidence = 0.55
    reasoning = "Mock-mode heuristic from structured inputs."
    if not risk.safe_to_trade:
        decision = "HOLD"
        confidence = 0.72
        reasoning = "Risk gate closed: stand down on new risk."
    elif portfolio.position_quantity > 0 and research.trend == "bearish" and research.sentiment_score < -0.1:
        decision = "SELL"
        confidence = 0.61
        reasoning = "Existing long into bearish mock stack; reduce exposure."
    elif portfolio.position_quantity == 0 and research.trend == "bullish" and risk.safe_to_trade:
        if competitive is not None and competitive.competitive_pressure == "high":
            decision = "HOLD"
            confidence = 0.6
            reasoning = "Bullish research but high competitive pressure; wait for clearer edge."
        else:
            decision = "BUY"
            confidence = 0.58
            reasoning = "Flat book, bullish mock research, risk allows starter size."
    logger.info("SeniorTrader mock path decision=%s", decision)
    return FinalTradingDecision(
        decision=decision,
        confidence=confidence,
        reasoning=reasoning,
        risk_summary=risk_summary,
        market_summary=market_summary,
        price_outlook=build_price_outlook(
            portfolio.symbol,
            research=research,
            base_confidence=confidence,
        ),
    )


def _llm_chain() -> Runnable[dict[str, Any], FinalTradingDecision]:
    messages = chat_messages_for_agent("senior_trader")
    prompt = ChatPromptTemplate.from_messages(messages)
    return prompt | structured_runnable(FinalTradingDecision)


def build_senior_trader_runnable() -> Runnable[dict[str, Any], FinalTradingDecision]:
    """
    Input keys: research, competitive, risk, portfolio.
    """

    def branch(inputs: dict[str, Any]) -> FinalTradingDecision:
        research: MarketResearchOutput = inputs["research"]
        risk: RiskAssessmentOutput = inputs["risk"]
        portfolio: PortfolioState = inputs["portfolio"]
        competitive = research.competitive
        settings = get_settings()
        if settings.mock_llm:
            return _mock_decide(research, risk, portfolio, competitive)
        research_json = json.dumps(research.model_dump(mode="json"), indent=2)
        competitive_json = json.dumps(
            competitive.model_dump(mode="json") if competitive else {},
            indent=2,
        )
        risk_json = json.dumps(risk.model_dump(mode="json"), indent=2)
        portfolio_json = json.dumps(portfolio.model_dump(mode="json"), indent=2)
        search_json = internet_search_json_for_agent("senior_trader", portfolio.symbol)
        maverick_mcp_json = maverick_mcp_json_for_agent("senior_trader", portfolio.symbol)
        chain = _llm_chain()
        return invoke_with_retry(
            chain,
            {
                "research_json": research_json,
                "competitive_json": competitive_json,
                "risk_json": risk_json,
                "portfolio_json": portfolio_json,
                "search_json": search_json,
                "maverick_mcp_json": maverick_mcp_json,
            },
        )

    return RunnableLambda(branch)


async def adecide(
    research: MarketResearchOutput,
    risk: RiskAssessmentOutput,
    portfolio: PortfolioState,
) -> FinalTradingDecision:
    competitive = research.competitive
    settings = get_settings()
    if settings.mock_llm:
        return _mock_decide(research, risk, portfolio, competitive)
    research_json = json.dumps(research.model_dump(mode="json"), indent=2)
    competitive_json = json.dumps(
        competitive.model_dump(mode="json") if competitive else {},
        indent=2,
    )
    risk_json = json.dumps(risk.model_dump(mode="json"), indent=2)
    portfolio_json = json.dumps(portfolio.model_dump(mode="json"), indent=2)
    search_json = internet_search_json_for_agent("senior_trader", portfolio.symbol)
    maverick_mcp_json = maverick_mcp_json_for_agent("senior_trader", portfolio.symbol)
    chain = _llm_chain()
    return await ainvoke_with_retry(
        chain,
        {
            "research_json": research_json,
            "competitive_json": competitive_json,
            "risk_json": risk_json,
            "portfolio_json": portfolio_json,
            "search_json": search_json,
            "maverick_mcp_json": maverick_mcp_json,
        },
    )
