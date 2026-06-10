"""Tests for Maverick MCP context gathering."""

from __future__ import annotations

import json
import os

os.environ.setdefault("MOCK_LLM", "true")

from tools.maverick_context import (
    gather_maverick_context,
    maverick_mcp_json_for_agent,
    maverick_tool_calls_for_agent,
)


def _clear_settings() -> None:
    from config.settings import get_settings

    get_settings.cache_clear()


def test_maverick_tool_calls_for_market_researcher() -> None:
    calls = maverick_tool_calls_for_agent("market_researcher", "xom")
    names = [name for name, _ in calls]
    assert "get_full_technical_analysis" in names
    assert calls[0][1]["ticker"] == "XOM"


def test_gather_maverick_context_mock_mode() -> None:
    _clear_settings()
    os.environ["MOCK_LLM"] = "true"
    _clear_settings()
    payload = gather_maverick_context("risk_advisor", "AAPL")
    assert payload["mock"] is True
    assert payload["provider"] == "maverick-mcp"
    assert "risk_adjusted_analysis" in payload["tools"]


def test_maverick_mcp_json_for_agent() -> None:
    _clear_settings()
    raw = maverick_mcp_json_for_agent("senior_trader", "MSFT")
    parsed = json.loads(raw)
    assert parsed["symbol"] == "MSFT"
    assert "tools" in parsed


def test_gather_maverick_context_disabled() -> None:
    _clear_settings()
    os.environ["MOCK_LLM"] = "false"
    os.environ["MAVERICK_MCP_ENABLED"] = "false"
    _clear_settings()
    payload = gather_maverick_context("coordinator", "TEST")
    assert payload["mock"] is True
    os.environ["MOCK_LLM"] = "true"
    os.environ.pop("MAVERICK_MCP_ENABLED", None)
    _clear_settings()


def test_root_exception_message_unwraps_taskgroup() -> None:
    from tools.maverick_mcp_client import _root_exception_message

    inner = ConnectionError("connection refused")
    group = ExceptionGroup("task group failed", [inner])
    assert "ConnectionError" in _root_exception_message(group)
    assert "connection refused" in _root_exception_message(group)
