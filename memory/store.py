"""In-memory and optional Redis-backed store."""

from __future__ import annotations

import json
import logging
from collections import deque
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Protocol, runtime_checkable

from config.settings import get_settings

logger = logging.getLogger(__name__)


@runtime_checkable
class MemoryStore(Protocol):
    """Minimal interface for trading memory."""

    def append_trade(self, record: dict[str, Any]) -> None: ...
    def append_decision(self, record: dict[str, Any]) -> None: ...
    def append_agent_output(self, agent: str, record: dict[str, Any]) -> None: ...


class InMemoryStore:
    """Thread-safe deque-backed store for dev and tests."""

    def __init__(self, max_items: int = 500) -> None:
        self._lock = Lock()
        self._trades: deque[dict[str, Any]] = deque(maxlen=max_items)
        self._decisions: deque[dict[str, Any]] = deque(maxlen=max_items)
        self._agent_outputs: deque[dict[str, Any]] = deque(maxlen=max_items)

    def _stamp(self, payload: dict[str, Any]) -> dict[str, Any]:
        stamped = dict(payload)
        stamped.setdefault("ts", datetime.now(timezone.utc).isoformat())
        return stamped

    def append_trade(self, record: dict[str, Any]) -> None:
        with self._lock:
            self._trades.append(self._stamp(record))
        logger.debug("Stored trade record keys=%s", list(record.keys()))

    def append_decision(self, record: dict[str, Any]) -> None:
        with self._lock:
            self._decisions.append(self._stamp(record))
        logger.debug("Stored decision record keys=%s", list(record.keys()))

    def append_agent_output(self, agent: str, record: dict[str, Any]) -> None:
        with self._lock:
            self._agent_outputs.append(self._stamp({"agent": agent, **record}))
        logger.debug("Stored agent_output agent=%s", agent)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "trades": list(self._trades),
                "decisions": list(self._decisions),
                "agent_outputs": list(self._agent_outputs),
            }


class RedisStore:
    """Thin Redis list wrapper; values are JSON strings."""

    def __init__(self, url: str, prefix: str = "tadvisor") -> None:
        import redis

        self._client = redis.Redis.from_url(url, decode_responses=True)
        self._prefix = prefix

    def _key(self, name: str) -> str:
        return f"{self._prefix}:{name}"

    def append_trade(self, record: dict[str, Any]) -> None:
        payload = dict(record)
        payload.setdefault("ts", datetime.now(timezone.utc).isoformat())
        self._client.rpush(self._key("trades"), json.dumps(payload))

    def append_decision(self, record: dict[str, Any]) -> None:
        payload = dict(record)
        payload.setdefault("ts", datetime.now(timezone.utc).isoformat())
        self._client.rpush(self._key("decisions"), json.dumps(payload))

    def append_agent_output(self, agent: str, record: dict[str, Any]) -> None:
        payload = {"agent": agent, **record}
        payload.setdefault("ts", datetime.now(timezone.utc).isoformat())
        self._client.rpush(self._key("agent_outputs"), json.dumps(payload))


def get_memory_store() -> MemoryStore:
    """Factory: Redis when REDIS_URL set, else in-memory singleton."""
    settings = get_settings()
    if settings.redis_url:
        try:
            return RedisStore(settings.redis_url)
        except Exception as exc:  # pragma: no cover - defensive
            logger.warning("Redis unavailable (%s); falling back to in-memory.", exc)
    return _IN_MEMORY_SINGLETON


_IN_MEMORY_SINGLETON: MemoryStore = InMemoryStore()
