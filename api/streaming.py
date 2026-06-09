"""NDJSON helpers for streaming API responses."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any

from schemas.agent.outputs import DecideStreamEvent


def encode_ndjson_line(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload) + "\n").encode("utf-8")


async def iter_decide_ndjson(events: AsyncIterator[DecideStreamEvent]) -> AsyncIterator[bytes]:
    async for event in events:
        yield encode_ndjson_line(event.model_dump(mode="json"))
