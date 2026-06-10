"""Optional Langfuse OpenTelemetry tracing for the trading orchestrator."""

from __future__ import annotations

import logging
import os
from collections.abc import Awaitable, Callable
from dataclasses import asdict, is_dataclass
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

_ready_logged = False


def _sync_langfuse_env_from_settings() -> None:
    """Ensure Langfuse SDK sees credentials from pydantic-loaded ``.env``."""
    from config.settings import get_settings

    s = get_settings()
    if s.langfuse_public_key:
        os.environ["LANGFUSE_PUBLIC_KEY"] = s.langfuse_public_key.strip()
    if s.langfuse_secret_key:
        os.environ["LANGFUSE_SECRET_KEY"] = s.langfuse_secret_key.strip()
    if s.langfuse_base_url:
        os.environ["LANGFUSE_BASE_URL"] = s.langfuse_base_url.strip().rstrip("/")
    # SDK gate (distinct from tadvisor's LANGFUSE_TRACING).
    os.environ["LANGFUSE_TRACING_ENABLED"] = (
        "true" if s.langfuse_sdk_tracing_enabled else "false"
    )


def get_langfuse_client() -> Any | None:
    """
    Return the Langfuse singleton client, or ``None`` if tracing is disabled,
    credentials are missing, or the ``langfuse`` package is not installed.
    """
    from config.settings import REPO_ROOT, get_settings

    global _ready_logged

    s = get_settings()
    if not s.langfuse_tracing_enabled():
        logger.debug(
            "Langfuse inactive: tadvisor LANGFUSE_TRACING=%s SDK LANGFUSE_TRACING_ENABLED=%s "
            "public_key=%s secret_key=%s env_file=%s",
            s.langfuse_tracing,
            s.langfuse_sdk_tracing_enabled,
            bool((s.langfuse_public_key or "").strip()),
            bool((s.langfuse_secret_key or "").strip()),
            REPO_ROOT / ".env",
        )
        return None
    _sync_langfuse_env_from_settings()
    try:
        from langfuse import get_client

        client = get_client()
        if not _ready_logged:
            base = (s.langfuse_base_url or "").strip() or os.environ.get(
                "LANGFUSE_BASE_URL", "https://cloud.langfuse.com"
            )
            logger.info("Langfuse tracing enabled; exporting spans to %s", base.rstrip("/"))
            _ready_logged = True
        return client
    except ImportError:
        logger.warning("Install langfuse to enable Langfuse tracing (pip install langfuse).")
        return None
    except Exception as exc:  # pragma: no cover - SDK init edge cases
        logger.warning("Langfuse client unavailable: %s", exc)
        return None


def flush_langfuse(client: Any | None) -> None:
    if client is None:
        return
    try:
        client.flush()
    except Exception as exc:  # pragma: no cover
        logger.warning("Langfuse flush failed: %s", exc)


def serialize_for_langfuse(value: Any) -> Any:
    """Convert tool/agent payloads to JSON-safe structures for Langfuse I/O."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if is_dataclass(value) and not isinstance(value, type):
        return asdict(value)
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        return dump(mode="json")
    if isinstance(value, dict):
        return {str(k): serialize_for_langfuse(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [serialize_for_langfuse(v) for v in value]
    return str(value)


def trace_tool_call(
    name: str,
    tool_input: dict[str, Any],
    fn: Callable[[], T],
    *,
    metadata: dict[str, Any] | None = None,
) -> T:
    """
    Run ``fn`` inside a Langfuse ``tool`` observation (input + output).

    No-op when Langfuse is disabled. Nests under the current OTEL span when
    invoked from an agent stage (coordinator, market_researcher, etc.).
    """
    lf = get_langfuse_client()
    if lf is None:
        return fn()

    obs_kwargs: dict[str, Any] = {
        "as_type": "tool",
        "name": name,
        "input": serialize_for_langfuse(tool_input),
    }
    if metadata:
        obs_kwargs["metadata"] = serialize_for_langfuse(metadata)

    with lf.start_as_current_observation(**obs_kwargs) as sp:
        try:
            result = fn()
            sp.update(output=serialize_for_langfuse(result))
            return result
        except Exception as exc:
            sp.update(level="ERROR", status_message=str(exc))
            raise


async def trace_tool_call_async(
    name: str,
    tool_input: dict[str, Any],
    fn: Callable[[], Awaitable[T]],
    *,
    metadata: dict[str, Any] | None = None,
) -> T:
    """Async variant of :func:`trace_tool_call`."""
    lf = get_langfuse_client()
    if lf is None:
        return await fn()

    obs_kwargs: dict[str, Any] = {
        "as_type": "tool",
        "name": name,
        "input": serialize_for_langfuse(tool_input),
    }
    if metadata:
        obs_kwargs["metadata"] = serialize_for_langfuse(metadata)

    with lf.start_as_current_observation(**obs_kwargs) as sp:
        try:
            result = await fn()
            sp.update(output=serialize_for_langfuse(result))
            return result
        except Exception as exc:
            sp.update(level="ERROR", status_message=str(exc))
            raise
