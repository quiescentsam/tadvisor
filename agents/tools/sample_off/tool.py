"""Would run if enabled; kept minimal for manifest / disabled-path tests."""

from __future__ import annotations

from typing import Any


def run(**_kwargs: Any) -> dict[str, Any]:
    return {"ok": True}
