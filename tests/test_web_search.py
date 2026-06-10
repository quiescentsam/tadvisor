"""Tests for configurable web search."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("MOCK_LLM", "true")

from tools.internet_search import (
    gather_internet_search,
    internet_search_json_for_agent,
    search_query_for_agent,
)
from tools.web_search import run_web_search


def _clear_settings() -> None:
    from config.settings import get_settings

    get_settings.cache_clear()


def test_search_query_for_agent() -> None:
    q = search_query_for_agent("market_researcher", "aapl")
    assert "AAPL" in q


def test_gather_internet_search_mock_mode() -> None:
    _clear_settings()
    os.environ["MOCK_LLM"] = "true"
    os.environ["WEB_SEARCH_PROVIDER"] = "duckduckgo"
    _clear_settings()
    payload = gather_internet_search("AAPL stock news")
    assert payload["mock"] is True
    assert payload["provider"] == "duckduckgo"
    assert len(payload["results"]) >= 1


def test_gather_internet_search_respects_provider_in_mock() -> None:
    _clear_settings()
    os.environ["MOCK_LLM"] = "true"
    os.environ["WEB_SEARCH_PROVIDER"] = "tavily"
    _clear_settings()
    payload = gather_internet_search("MSFT outlook")
    assert payload["mock"] is True
    assert payload["provider"] == "tavily"
    assert "tavily" in payload["results"][0]["title"]


def test_internet_search_json_for_agent() -> None:
    _clear_settings()
    raw = internet_search_json_for_agent("senior_trader", "MSFT")
    assert "MSFT" in raw
    assert "results" in raw


def test_gather_internet_search_disabled() -> None:
    _clear_settings()
    os.environ["MOCK_LLM"] = "false"
    os.environ["WEB_SEARCH_ENABLED"] = "false"
    os.environ["WEB_SEARCH_PROVIDER"] = "serper"
    _clear_settings()
    payload = gather_internet_search("TEST query")
    assert payload["mock"] is True
    assert payload["provider"] == "serper"
    os.environ["MOCK_LLM"] = "true"
    os.environ.pop("WEB_SEARCH_ENABLED", None)
    os.environ.pop("WEB_SEARCH_PROVIDER", None)
    _clear_settings()


def test_run_web_search_tavily_requires_api_key() -> None:
    _clear_settings()
    os.environ["MOCK_LLM"] = "false"
    os.environ["WEB_SEARCH_PROVIDER"] = "tavily"
    os.environ.pop("TAVILY_API_KEY", None)
    _clear_settings()
    payload = run_web_search("AAPL news", provider="tavily")
    assert payload["provider"] == "tavily"
    assert payload["results"] == []
    assert "TAVILY_API_KEY" in payload["error"]
    os.environ["MOCK_LLM"] = "true"
    _clear_settings()


def test_run_web_search_serper_requires_api_key() -> None:
    _clear_settings()
    os.environ["MOCK_LLM"] = "false"
    os.environ.pop("SERPER_API_KEY", None)
    _clear_settings()
    payload = run_web_search("AAPL news", provider="serper")
    assert payload["provider"] == "serper"
    assert payload["results"] == []
    assert "SERPER_API_KEY" in payload["error"]
    os.environ["MOCK_LLM"] = "true"
    _clear_settings()


@pytest.fixture(autouse=True)
def _reset_env() -> None:
    yield
    os.environ["MOCK_LLM"] = "true"
    os.environ.pop("WEB_SEARCH_PROVIDER", None)
    os.environ.pop("WEB_SEARCH_ENABLED", None)
    os.environ.pop("TAVILY_API_KEY", None)
    os.environ.pop("SERPER_API_KEY", None)
    _clear_settings()
