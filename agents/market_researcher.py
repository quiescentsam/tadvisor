"""Market Researcher: tool-grounded structured research output."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnableLambda

from agents.llm_factory import ainvoke_with_retry, invoke_with_retry, structured_runnable
from config.settings import get_settings
from schemas.agent.outputs import MarketResearchOutput, OHLCVBar, PortfolioState
from tools.market_data import market_data_tool
from tools.news_sentiment import news_sentiment_tool

logger = logging.getLogger(__name__)

MARKET_RESEARCHER_SYSTEM = """You are the Market Researcher agent in a professional trading stack.
You MUST ground conclusions in the provided tool JSON only (mock data). Do not invent live prices.
Return structured output matching the schema: trend, technical_signals, sentiment alignment, key levels, and notes.
If data is ambiguous, prefer neutral trend and explain briefly in notes."""


def _gather_tool_payload(symbol: str) -> dict[str, Any]:
    md = market_data_tool.invoke({"symbol": symbol})
    news = news_sentiment_tool.invoke({"symbol": symbol})
    return {"market_data": md, "news": news}


def _mock_from_tools(symbol: str, tools: dict[str, Any]) -> MarketResearchOutput:
    bars_raw = tools["market_data"]["bars"]
    bars = [OHLCVBar(**b) for b in bars_raw[-5:]]
    closes = [b.close for b in bars]
    opens = [b.open for b in bars]
    trend: Literal["bullish", "bearish", "neutral"] = "neutral"
    if closes and opens:
        if closes[-1] > opens[0] * 1.01:
            trend = "bullish"
        elif closes[-1] < opens[0] * 0.99:
            trend = "bearish"
    sentiment = float(tools["news"]["sentiment_score"])
    lows = [b.low for b in bars]
    highs = [b.high for b in bars]
    signals: list[str] = []
    if closes:
        if closes[-1] == max(closes):
            signals.append("local_high")
        if closes[-1] == min(closes):
            signals.append("local_low")
    if sentiment > 0.2:
        signals.append("positive_sentiment")
    elif sentiment < -0.2:
        signals.append("negative_sentiment")
    return MarketResearchOutput(
        symbol=symbol.upper(),
        trend=trend,
        technical_signals=signals or ["no_clear_pattern"],
        sentiment_score=sentiment,
        key_levels={
            "support": min(lows) if lows else 0.0,
            "resistance": max(highs) if highs else 0.0,
        },
        recent_bars=bars,
        notes="Mock-mode synthesis from OHLCV + headlines only.",
    )


def _llm_chain() -> Runnable[dict[str, Any], MarketResearchOutput]:
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", MARKET_RESEARCHER_SYSTEM),
            (
                "human",
                "Symbol: {symbol}\nTool JSON (ground truth for this turn):\n{tool_json}",
            ),
        ]
    )
    return prompt | structured_runnable(MarketResearchOutput)


def build_market_researcher_runnable() -> Runnable[dict[str, Any], MarketResearchOutput]:
    """
    LCEL runnable: enrich with tool payloads, then structured LLM or deterministic mock.
    Input: { "symbol": str, "portfolio"?: PortfolioState }
    """

    def branch(inputs: dict[str, Any]) -> MarketResearchOutput:
        symbol = inputs["symbol"]
        tools = _gather_tool_payload(symbol)
        settings = get_settings()
        if settings.mock_llm:
            logger.info("MarketResearcher mock path symbol=%s", symbol)
            return _mock_from_tools(symbol, tools)
        tool_json = json.dumps(tools, indent=2)
        chain = _llm_chain()
        return invoke_with_retry(chain, {"symbol": symbol, "tool_json": tool_json})

    return RunnableLambda(branch)


async def aresearch(symbol: str, _portfolio: PortfolioState | None = None) -> MarketResearchOutput:
    """Async entrypoint for tests and FastAPI."""
    tools = _gather_tool_payload(symbol)
    settings = get_settings()
    if settings.mock_llm:
        logger.info("MarketResearcher async mock symbol=%s", symbol)
        return _mock_from_tools(symbol, tools)
    tool_json = json.dumps(tools, indent=2)
    chain = _llm_chain()
    return await ainvoke_with_retry(chain, {"symbol": symbol, "tool_json": tool_json})


def build_market_researcher_graph() -> Runnable[dict[str, Any], MarketResearchOutput]:
    """Alias for compatibility; graph is a single Lambda for this scaffold."""
    return build_market_researcher_runnable()
