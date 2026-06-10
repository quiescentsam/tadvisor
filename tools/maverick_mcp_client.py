"""MCP client for the Maverick stock-analysis server (streamable HTTP)."""

from __future__ import annotations

import asyncio
import concurrent.futures
import json
import logging
from datetime import timedelta
from typing import Any

from config.langfuse_tracing import trace_tool_call, trace_tool_call_async
from mcp import ClientSession, types
from mcp.client.streamable_http import streamablehttp_client

logger = logging.getLogger(__name__)

_MAVERICK_START_HINT = (
    "Start Maverick MCP separately (see https://github.com/wshobson/maverick-mcp): "
    "cd maverick-mcp && make dev"
)


def _root_exception_message(exc: BaseException) -> str:
    """Flatten ExceptionGroup / TaskGroup wrappers from the MCP HTTP client."""
    if isinstance(exc, BaseExceptionGroup):
        if exc.exceptions:
            return _root_exception_message(exc.exceptions[0])
        return str(exc)
    return f"{type(exc).__name__}: {exc}"


def _connection_hint(message: str) -> str:
    lower = message.lower()
    if "connect" in lower or "connection refused" in lower or "attempts failed" in lower:
        return _MAVERICK_START_HINT
    return ""


def _content_to_data(result: types.CallToolResult) -> Any:
    if result.structuredContent is not None:
        return result.structuredContent
    texts: list[str] = []
    for item in result.content or []:
        if getattr(item, "type", None) == "text" and getattr(item, "text", None):
            texts.append(item.text)
    if not texts:
        return {}
    if len(texts) == 1:
        try:
            return json.loads(texts[0])
        except json.JSONDecodeError:
            return {"text": texts[0]}
    return {"text": texts}


async def _invoke_maverick_tool(
    session: ClientSession,
    name: str,
    arguments: dict[str, Any],
    *,
    timeout: float,
) -> Any:
    async def _call() -> Any:
        result = await session.call_tool(
            name,
            arguments or {},
            read_timeout_seconds=timedelta(seconds=timeout),
        )
        if result.isError:
            return {"error": True, "detail": _content_to_data(result)}
        return _content_to_data(result)

    try:
        return await trace_tool_call_async(
            f"maverick:{name}",
            arguments or {},
            _call,
            metadata={"provider": "maverick-mcp"},
        )
    except Exception as exc:
        message = _root_exception_message(exc)
        logger.warning("Maverick MCP tool %s failed: %s", name, message)
        return {"error": message}


async def _call_tools_on_session(
    session: ClientSession,
    calls: list[tuple[str, dict[str, Any]]],
    *,
    timeout: float,
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name, arguments in calls:
        out[name] = await _invoke_maverick_tool(
            session,
            name,
            arguments or {},
            timeout=timeout,
        )
    return out


async def call_maverick_tools_async(
    calls: list[tuple[str, dict[str, Any]]],
    *,
    url: str,
    timeout: float,
) -> dict[str, Any]:
    """Open one MCP session and invoke a batch of Maverick tools."""
    if not calls:
        return {}
    try:
        async with streamablehttp_client(url) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                return await _call_tools_on_session(session, calls, timeout=timeout)
    except Exception as exc:
        message = _root_exception_message(exc)
        hint = _connection_hint(message)
        logger.warning(
            "Maverick MCP unavailable at %s: %s%s",
            url,
            message,
            f" ({hint})" if hint else "",
        )
        payload: dict[str, Any] = {"error": message, "server_url": url}
        if hint:
            payload["hint"] = hint

        def _failed(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
            return trace_tool_call(
                f"maverick:{name}",
                arguments or {},
                lambda: dict(payload),
                metadata={"provider": "maverick-mcp", "connection_error": True},
            )

        return {name: _failed(name, args) for name, args in calls}


async def call_maverick_tool_async(
    name: str,
    arguments: dict[str, Any] | None,
    *,
    url: str,
    timeout: float,
) -> Any:
    """Invoke one Maverick MCP tool; returns parsed JSON or an error dict."""
    tools = await call_maverick_tools_async(
        [(name, arguments or {})],
        url=url,
        timeout=timeout,
    )
    return tools.get(name, {"error": "tool call returned no result"})


def call_maverick_tools_sync(
    calls: list[tuple[str, dict[str, Any]]],
    *,
    url: str,
    timeout: float,
) -> dict[str, Any]:
    """Sync wrapper safe from sync code and from inside a running event loop."""
    coro = call_maverick_tools_async(calls, url=url, timeout=timeout)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()
