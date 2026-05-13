"""Async retry with exponential backoff for resilient hourly workflow steps."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


async def async_retry(
    fn: Callable[[], Awaitable[T]],
    *,
    attempts: int = 3,
    base_delay_seconds: float = 0.5,
    max_delay_seconds: float = 8.0,
    name: str = "operation",
) -> T:
    """
    Run async `fn`; on failure retry with exponential backoff (full jitter optional — use fixed backoff for determinism in tests).
    """
    delay = base_delay_seconds
    last_exc: BaseException | None = None
    for i in range(attempts):
        try:
            return await fn()
        except Exception as exc:
            last_exc = exc
            if i == attempts - 1:
                logger.error("%s failed after %s attempts: %s", name, attempts, exc)
                raise
            logger.warning("%s attempt %s/%s failed: %s — retry in %.2fs", name, i + 1, attempts, exc, delay)
            await asyncio.sleep(delay)
            delay = min(max_delay_seconds, delay * 2.0)
    assert last_exc is not None
    raise last_exc
