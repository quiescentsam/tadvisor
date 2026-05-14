"""Senior Trader: aggregates research + risk into a final trade decision."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnableLambda

from agents.llm_factory import ainvoke_with_retry, invoke_with_retry, structured_runnable
from config.settings import get_settings
from schemas.agent.outputs import (
    FinalTradingDecision,
    MarketResearchOutput,
    PortfolioState,
    RiskAssessmentOutput,
)

logger = logging.getLogger(__name__)

SENIOR_TRADER_SYSTEM = """You are the Senior Trader agent with capital allocation authority.
You receive structured JSON from Market Research and Risk Advisor only—treat it as authoritative for this turn.
Rules:
- If risk.safe_to_trade is false, you should normally choose HOLD unless risk clearly allows a risk-reducing SELL of an existing long (use judgment from position_quantity).
- Respect concentration: do not advocate BUY that implies exceeding risk.max_allowed_size_fraction without strong edge and acceptable risk.
- Summarize market and risk for the user-facing fields market_summary and risk_summary.
Output the final schema with decision BUY|SELL|HOLD, confidence in [0,1], and concise reasoning."""


def _mock_decide(
    research: MarketResearchOutput,
    risk: RiskAssessmentOutput,
    portfolio: PortfolioState,
) -> FinalTradingDecision:
    market_summary = (
        f"{research.symbol} trend={research.trend}, sentiment={research.sentiment_score:.2f}, "
        f"signals={','.join(research.technical_signals[:3])}"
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
    )


def _llm_chain() -> Runnable[dict[str, Any], FinalTradingDecision]:
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", SENIOR_TRADER_SYSTEM),
            (
                "human",
                "MarketResearch JSON:\n{research_json}\n\n"
                "RiskAssessment JSON:\n{risk_json}\n\n"
                "Portfolio JSON:\n{portfolio_json}",
            ),
        ]
    )
    return prompt | structured_runnable(FinalTradingDecision)


def build_senior_trader_runnable() -> Runnable[dict[str, Any], FinalTradingDecision]:
    """
    Input keys: research (MarketResearchOutput), risk (RiskAssessmentOutput),
    portfolio (PortfolioState).
    """

    def branch(inputs: dict[str, Any]) -> FinalTradingDecision:
        research: MarketResearchOutput = inputs["research"]
        risk: RiskAssessmentOutput = inputs["risk"]
        portfolio: PortfolioState = inputs["portfolio"]
        settings = get_settings()
        if settings.mock_llm:
            return _mock_decide(research, risk, portfolio)
        research_json = json.dumps(research.model_dump(mode="json"), indent=2)
        risk_json = json.dumps(risk.model_dump(mode="json"), indent=2)
        portfolio_json = json.dumps(portfolio.model_dump(mode="json"), indent=2)
        chain = _llm_chain()
        return invoke_with_retry(
            chain,
            {
                "research_json": research_json,
                "risk_json": risk_json,
                "portfolio_json": portfolio_json,
            },
        )

    return RunnableLambda(branch)


async def adecide(
    research: MarketResearchOutput,
    risk: RiskAssessmentOutput,
    portfolio: PortfolioState,
) -> FinalTradingDecision:
    settings = get_settings()
    if settings.mock_llm:
        return _mock_decide(research, risk, portfolio)
    research_json = json.dumps(research.model_dump(mode="json"), indent=2)
    risk_json = json.dumps(risk.model_dump(mode="json"), indent=2)
    portfolio_json = json.dumps(portfolio.model_dump(mode="json"), indent=2)
    chain = _llm_chain()
    return await ainvoke_with_retry(
        chain,
        {
            "research_json": research_json,
            "risk_json": risk_json,
            "portfolio_json": portfolio_json,
        },
    )
