"""Langfuse tool observation helpers."""

from __future__ import annotations

import asyncio
from unittest.mock import MagicMock, patch

from config.langfuse_tracing import (
    serialize_for_langfuse,
    trace_tool_call,
    trace_tool_call_async,
)
from tools.ticker_lookup import TickerLookupResult


def test_serialize_for_langfuse_dataclass() -> None:
    row = TickerLookupResult(symbol="AAPL", valid=True, exchange="NASDAQ")
    payload = serialize_for_langfuse(row)
    assert payload["symbol"] == "AAPL"
    assert payload["valid"] is True


def test_trace_tool_call_no_client() -> None:
    with patch("config.langfuse_tracing.get_langfuse_client", return_value=None):
        out = trace_tool_call("demo", {"x": 1}, lambda: {"y": 2})
    assert out == {"y": 2}


def test_trace_tool_call_records_input_output() -> None:
    mock_span = MagicMock()
    mock_client = MagicMock()
    mock_client.start_as_current_observation.return_value.__enter__ = MagicMock(
        return_value=mock_span
    )
    mock_client.start_as_current_observation.return_value.__exit__ = MagicMock(
        return_value=False
    )

    with patch("config.langfuse_tracing.get_langfuse_client", return_value=mock_client):
        out = trace_tool_call("market_data", {"symbol": "AAPL"}, lambda: {"bars": []})

    assert out == {"bars": []}
    mock_client.start_as_current_observation.assert_called_once()
    kwargs = mock_client.start_as_current_observation.call_args.kwargs
    assert kwargs["as_type"] == "tool"
    assert kwargs["name"] == "market_data"
    assert kwargs["input"] == {"symbol": "AAPL"}
    mock_span.update.assert_called_once_with(output={"bars": []})


def test_trace_tool_call_async_records_output() -> None:
    mock_span = MagicMock()
    mock_client = MagicMock()
    mock_client.start_as_current_observation.return_value.__enter__ = MagicMock(
        return_value=mock_span
    )
    mock_client.start_as_current_observation.return_value.__exit__ = MagicMock(
        return_value=False
    )

    async def _fn() -> dict[str, str]:
        return {"status": "ok"}

    async def _run() -> dict[str, str]:
        with patch("config.langfuse_tracing.get_langfuse_client", return_value=mock_client):
            return await trace_tool_call_async("maverick:get_stock_info", {"ticker": "AAPL"}, _fn)

    out = asyncio.run(_run())
    assert out == {"status": "ok"}
    mock_span.update.assert_called_once_with(output={"status": "ok"})
