"""Configurable web search providers for agent internet context."""

from __future__ import annotations

import logging
from typing import Any, Literal

import httpx
from langchain_core.tools import tool

from config.settings import WebSearchProvider, get_settings

logger = logging.getLogger(__name__)

SearchResult = dict[str, str]


def _normalize_results(rows: list[dict[str, Any]]) -> list[SearchResult]:
    out: list[SearchResult] = []
    for row in rows:
        out.append(
            {
                "title": str(row.get("title") or row.get("name") or ""),
                "url": str(row.get("href") or row.get("url") or row.get("link") or ""),
                "snippet": str(
                    row.get("body")
                    or row.get("snippet")
                    or row.get("content")
                    or row.get("description")
                    or ""
                ),
            }
        )
    return out


def _clamp_max_results(max_results: int) -> int:
    return max(1, min(max_results, 10))


def duckduckgo_text_search(query: str, *, max_results: int = 5) -> list[SearchResult]:
    """Run DuckDuckGo text search and return normalized result rows."""
    from ddgs import DDGS

    with DDGS() as ddgs:
        raw = list(ddgs.text(query, max_results=_clamp_max_results(max_results)))
    return _normalize_results(raw)


def tavily_text_search(
    query: str,
    *,
    api_key: str,
    max_results: int = 5,
    timeout: float = 10.0,
) -> list[SearchResult]:
    """Run Tavily search API."""
    response = httpx.post(
        "https://api.tavily.com/search",
        json={
            "api_key": api_key,
            "query": query,
            "max_results": _clamp_max_results(max_results),
        },
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    return _normalize_results(list(data.get("results") or []))


def serper_text_search(
    query: str,
    *,
    api_key: str,
    max_results: int = 5,
    timeout: float = 10.0,
) -> list[SearchResult]:
    """Run Serper (Google) search API."""
    response = httpx.post(
        "https://google.serper.dev/search",
        json={"q": query, "num": _clamp_max_results(max_results)},
        headers={"X-API-KEY": api_key},
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    return _normalize_results(list(data.get("organic") or []))


def _empty_payload(
    query: str,
    provider: WebSearchProvider,
    *,
    error: str,
) -> dict[str, Any]:
    return {
        "query": query,
        "provider": provider,
        "results": [],
        "error": error,
    }


def run_web_search(
    query: str,
    *,
    provider: WebSearchProvider | None = None,
    max_results: int | None = None,
) -> dict[str, Any]:
    """
    Search the public web using the configured provider.

    Provider comes from ``WEB_SEARCH_PROVIDER`` when ``provider`` is omitted.
    """
    settings = get_settings()
    q = (query or "").strip()
    chosen: WebSearchProvider = provider or settings.web_search_provider
    limit = _clamp_max_results(max_results or settings.web_search_max_results)

    if not q:
        return _empty_payload("", chosen, error="query is required")

    logger.debug("run_web_search provider=%s query=%s max_results=%s", chosen, q, limit)
    try:
        if chosen == "duckduckgo":
            results = duckduckgo_text_search(q, max_results=limit)
        elif chosen == "tavily":
            api_key = (settings.tavily_api_key or "").strip()
            if not api_key:
                return _empty_payload(
                    q,
                    chosen,
                    error="TAVILY_API_KEY is required when WEB_SEARCH_PROVIDER=tavily",
                )
            results = tavily_text_search(
                q,
                api_key=api_key,
                max_results=limit,
                timeout=settings.web_search_timeout,
            )
        elif chosen == "serper":
            api_key = (settings.serper_api_key or "").strip()
            if not api_key:
                return _empty_payload(
                    q,
                    chosen,
                    error="SERPER_API_KEY is required when WEB_SEARCH_PROVIDER=serper",
                )
            results = serper_text_search(
                q,
                api_key=api_key,
                max_results=limit,
                timeout=settings.web_search_timeout,
            )
        else:  # pragma: no cover - Literal exhaustiveness
            return _empty_payload(q, chosen, error=f"unsupported provider: {chosen}")
    except Exception as exc:
        logger.warning("run_web_search failed provider=%s query=%s: %s", chosen, q, exc)
        return _empty_payload(q, chosen, error=str(exc))

    return {
        "query": q,
        "provider": chosen,
        "results": results,
    }


@tool
def web_search_tool(query: str, max_results: int = 5) -> dict[str, Any]:
    """Search the public web using ``WEB_SEARCH_PROVIDER`` from settings."""
    return run_web_search(query, max_results=max_results)
