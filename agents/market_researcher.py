"""Market Researcher: tool-grounded structured research output."""

from __future__ import annotations

import json
import logging
from typing import Any, Literal

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnableLambda

from agents.competitive_analyser import acompetitive_analyse, build_competitive_analyser_runnable
from agents.llm_factory import ainvoke_with_retry, invoke_with_retry, structured_runnable
from agents.prompt_loader import chat_messages_for_agent
from config.settings import get_settings
from schemas.agent.outputs import MarketResearchOutput, OHLCVBar, PortfolioState
from tools.market_data import market_data_tool
from tools.internet_search import internet_search_json_for_agent
from tools.maverick_context import maverick_mcp_json_for_agent
from tools.news_sentiment import news_sentiment_tool

logger = logging.getLogger(__name__)


def _gather_tool_payload(symbol: str) -> dict[str, Any]:
    md = market_data_tool.invoke({"symbol": symbol})
    news = news_sentiment_tool.invoke({"symbol": symbol})
    return {"market_data": md, "news": news}


def _mock_needs_competitive(out: MarketResearchOutput, tools: dict[str, Any]) -> bool:
    """Mock heuristic: invoke competitive analyser when sentiment or trend is inconclusive."""
    sentiment = float(tools["news"]["sentiment_score"])
    if abs(sentiment) >= 0.15:
        return True
    if out.trend == "neutral" and out.technical_signals:
        return True
    return False


def _run_competitive_sync(
    symbol: str,
    portfolio: PortfolioState | None,
    research: MarketResearchOutput,
) -> MarketResearchOutput:
    competitive = build_competitive_analyser_runnable().invoke(
        {"symbol": symbol, "portfolio": portfolio, "research": research}
    )
    logger.info("MarketResearcher invoked competitive_analyser symbol=%s", symbol)
    notes = research.notes
    if competitive.notes:
        notes = f"{notes} Competitive: {competitive.notes}".strip()
    return research.model_copy(
        update={
            "needs_competitive_analysis": True,
            "competitive": competitive,
            "notes": notes,
        }
    )


async def _run_competitive_async(
    symbol: str,
    portfolio: PortfolioState | None,
    research: MarketResearchOutput,
) -> MarketResearchOutput:
    competitive = await acompetitive_analyse(symbol, portfolio, research)
    logger.info("MarketResearcher invoked competitive_analyser symbol=%s", symbol)
    notes = research.notes
    if competitive.notes:
        notes = f"{notes} Competitive: {competitive.notes}".strip()
    return research.model_copy(
        update={
            "needs_competitive_analysis": True,
            "competitive": competitive,
            "notes": notes,
        }
    )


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
    base = MarketResearchOutput(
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
    if _mock_needs_competitive(base, tools):
        return _run_competitive_sync(symbol, None, base)
    return base


def _llm_chain() -> Runnable[dict[str, Any], MarketResearchOutput]:
    messages = chat_messages_for_agent("market_researcher")
    prompt = ChatPromptTemplate.from_messages(messages)
    return prompt | structured_runnable(MarketResearchOutput)


def build_market_researcher_runnable() -> Runnable[dict[str, Any], MarketResearchOutput]:
    """
    LCEL runnable: enrich with tool payloads, then structured LLM or deterministic mock.
    Input: { "symbol": str, "portfolio"?: PortfolioState }
    """

    def branch(inputs: dict[str, Any]) -> MarketResearchOutput:
        symbol = inputs["symbol"]
        portfolio: PortfolioState | None = inputs.get("portfolio")
        tools = _gather_tool_payload(symbol)
        settings = get_settings()
        if settings.mock_llm:
            logger.info("MarketResearcher mock path symbol=%s", symbol)
            return _mock_from_tools(symbol, tools)
        tool_json = json.dumps(tools, indent=2)
        search_json = internet_search_json_for_agent("market_researcher", symbol)
        maverick_mcp_json = maverick_mcp_json_for_agent("market_researcher", symbol)
        chain = _llm_chain()
        out = invoke_with_retry(
            chain,
            {
                "symbol": symbol,
                "tool_json": tool_json,
                "search_json": search_json,
                "maverick_mcp_json": maverick_mcp_json,
            },
        )
        if out.needs_competitive_analysis:
            return _run_competitive_sync(symbol, portfolio, out)
        return out

    return RunnableLambda(branch)


async def aresearch(
    symbol: str,
    portfolio: PortfolioState | None = None,
) -> MarketResearchOutput:
    """Async entrypoint for tests and FastAPI."""
    tools = _gather_tool_payload(symbol)
    settings = get_settings()
    if settings.mock_llm:
        logger.info("MarketResearcher async mock symbol=%s", symbol)
        return _mock_from_tools(symbol, tools)
    tool_json = json.dumps(tools, indent=2)
    search_json = internet_search_json_for_agent("market_researcher", symbol)
    maverick_mcp_json = maverick_mcp_json_for_agent("market_researcher", symbol)
    chain = _llm_chain()
    out = await ainvoke_with_retry(
        chain,
        {
            "symbol": symbol,
            "tool_json": tool_json,
            "search_json": search_json,
            "maverick_mcp_json": maverick_mcp_json,
        },
    )
    if out.needs_competitive_analysis:
        return await _run_competitive_async(symbol, portfolio, out)
    return out


def build_market_researcher_graph() -> Runnable[dict[str, Any], MarketResearchOutput]:
    """Alias for compatibility; graph is a single Lambda for this scaffold."""
    return build_market_researcher_runnable()
