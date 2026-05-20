"""Echo harness tool — no network."""

from __future__ import annotations

from typing import Any


def run(message: str = "") -> dict[str, Any]:
    """Echo ``message`` for independent tool testing."""
    return {"message": message}
