"""Shared internet search context for all agents."""

from __future__ import annotations

import json
import logging
from typing import Any

from config.langfuse_tracing import trace_tool_call
from config.settings import WebSearchProvider, get_settings
from tools.web_search import run_web_search

logger = logging.getLogger(__name__)

_AGENT_QUERIES: dict[str, str] = {
    "coordinator": "{symbol} stock market trading news",
    "market_researcher": "{symbol} stock price news analyst sentiment",
    "competitive_analyser": "{symbol} competitors industry peers stock",
    "risk_advisor": "{symbol} stock volatility risk earnings",
    "senior_trader": "{symbol} stock buy sell outlook trading",
}


def search_query_for_agent(agent: str, symbol: str) -> str:
    """Build a default web search query for an agent and ticker."""
    sym = (symbol or "UNKNOWN").strip().upper()
    template = _AGENT_QUERIES.get(agent, "{symbol} stock market")
    return template.format(symbol=sym)


def _mock_search(query: str, provider: WebSearchProvider) -> dict[str, Any]:
    return {
        "query": query,
        "provider": provider,
        "mock": True,
        "results": [
            {
                "title": f"Mock search ({provider}): {query}",
                "url": "https://example.com/mock-search",
                "snippet": "Synthetic search result for offline or MOCK_LLM runs.",
            },
            {
                "title": "Desk notes: verify live headlines when MOCK_LLM=false",
                "url": "https://example.com/mock-search-2",
                "snippet": "Use internet search as supplementary context, not sole ground truth.",
            },
        ],
    }


def _gather_internet_search_impl(query: str) -> dict[str, Any]:
    settings = get_settings()
    provider = settings.web_search_provider
    q = (query or "").strip()
    if not q:
        return {"query": "", "provider": provider, "results": [], "error": "query is required"}

    if settings.mock_llm or not settings.web_search_enabled:
        return _mock_search(q, provider)

    payload = run_web_search(q, provider=provider, max_results=settings.web_search_max_results)
    logger.info(
        "Internet search provider=%s query=%s results=%s",
        payload.get("provider"),
        q,
        len(payload.get("results") or []),
    )
    return payload


def gather_internet_search(query: str) -> dict[str, Any]:
    """
    Return web search JSON for prompts.

    Provider: ``WEB_SEARCH_PROVIDER`` (duckduckgo | tavily | serper).
    Uses mock rows when ``MOCK_LLM=true`` or ``WEB_SEARCH_ENABLED=false``.
    """
    settings = get_settings()
    return trace_tool_call(
        "web_search",
        {
            "query": (query or "").strip(),
            "provider": settings.web_search_provider,
        },
        lambda: _gather_internet_search_impl(query),
    )


def internet_search_json_for_agent(agent: str, symbol: str, *, indent: int = 2) -> str:
    """JSON string of web search results tailored to the agent role."""
    query = search_query_for_agent(agent, symbol)
    return json.dumps(gather_internet_search(query), indent=indent)
