"""Gather Maverick MCP tool output for tadvisor agents."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

from config.langfuse_tracing import trace_tool_call
from config.settings import get_settings
from tools.maverick_mcp_client import call_maverick_tools_sync

logger = logging.getLogger(__name__)


def _sym(symbol: str) -> str:
    return (symbol or "UNKNOWN").strip().upper()


def _coordinator_calls(symbol: str) -> list[tuple[str, dict[str, Any]]]:
    ticker = _sym(symbol)
    return [
        ("get_stock_info", {"ticker": ticker}),
    ]


def _market_researcher_calls(symbol: str) -> list[tuple[str, dict[str, Any]]]:
    ticker = _sym(symbol)
    return [
        ("get_full_technical_analysis", {"ticker": ticker, "days": 90}),
        ("get_news_sentiment", {"ticker": ticker, "timeframe": "7d", "limit": 10}),
        ("fetch_stock_data", {"ticker": ticker}),
    ]


def _competitive_analyser_calls(symbol: str) -> list[tuple[str, dict[str, Any]]]:
    ticker = _sym(symbol)
    return [
        ("compare_tickers", {"tickers": [ticker], "days": 30}),
        ("get_maverick_stocks", {"limit": 10}),
    ]


def _risk_advisor_calls(symbol: str) -> list[tuple[str, dict[str, Any]]]:
    ticker = _sym(symbol)
    return [
        ("risk_adjusted_analysis", {"ticker": ticker, "risk_level": 50.0}),
    ]


def _senior_trader_calls(symbol: str) -> list[tuple[str, dict[str, Any]]]:
    ticker = _sym(symbol)
    return [
        ("get_full_technical_analysis", {"ticker": ticker, "days": 90}),
        ("risk_adjusted_analysis", {"ticker": ticker, "risk_level": 50.0}),
    ]


_AGENT_CALLS: dict[str, Callable[[str], list[tuple[str, dict[str, Any]]]]] = {
    "coordinator": _coordinator_calls,
    "market_researcher": _market_researcher_calls,
    "competitive_analyser": _competitive_analyser_calls,
    "risk_advisor": _risk_advisor_calls,
    "senior_trader": _senior_trader_calls,
}


def maverick_tool_calls_for_agent(agent: str, symbol: str) -> list[tuple[str, dict[str, Any]]]:
    builder = _AGENT_CALLS.get(agent, _coordinator_calls)
    return builder(symbol)


def _mock_maverick_tool_result(name: str, arguments: dict[str, Any], ticker: str) -> dict[str, Any]:
    return {
        "note": "Synthetic Maverick MCP payload for MOCK_LLM or disabled MCP.",
        "ticker": ticker,
        "arguments": arguments,
    }


def _mock_maverick_context(agent: str, symbol: str) -> dict[str, Any]:
    ticker = _sym(symbol)
    calls = maverick_tool_calls_for_agent(agent, symbol)
    tools: dict[str, Any] = {}
    for name, arguments in calls:
        tools[name] = trace_tool_call(
            f"maverick:{name}",
            arguments or {},
            lambda n=name, a=arguments, t=ticker: _mock_maverick_tool_result(n, a, t),
            metadata={"provider": "maverick-mcp", "mock": True},
        )
    return {
        "provider": "maverick-mcp",
        "mock": True,
        "symbol": ticker,
        "agent": agent,
        "tools": tools,
    }


def gather_maverick_context(agent: str, symbol: str) -> dict[str, Any]:
    """
    Call configured Maverick MCP tools for an agent role.

    Requires MaverickMCP running (default ``http://localhost:8003/mcp/``).
    """
    settings = get_settings()
    ticker = _sym(symbol)
    calls = maverick_tool_calls_for_agent(agent, ticker)

    if settings.mock_llm or not settings.maverick_mcp_enabled:
        return _mock_maverick_context(agent, ticker)

    url = settings.maverick_mcp_url.rstrip("/") + "/"
    tools = call_maverick_tools_sync(
        calls,
        url=url,
        timeout=settings.maverick_mcp_timeout,
    )
    logger.info(
        "Maverick MCP agent=%s symbol=%s tools=%s",
        agent,
        ticker,
        list(tools.keys()),
    )
    return {
        "provider": "maverick-mcp",
        "symbol": ticker,
        "agent": agent,
        "server_url": url,
        "tools": tools,
    }


def maverick_mcp_json_for_agent(agent: str, symbol: str, *, indent: int = 2) -> str:
    """JSON string of Maverick MCP tool results for prompts."""
    return json.dumps(gather_maverick_context(agent, symbol), indent=indent)
