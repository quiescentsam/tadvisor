"""Mock market data provider (async, production-swappable interface)."""

from __future__ import annotations

import random
from collections.abc import Iterable
from typing import Protocol, runtime_checkable


@runtime_checkable
class MarketDataProvider(Protocol):
    async def get_last_prices(self, symbols: Iterable[str]) -> dict[str, float]: ...


class MockMarketDataProvider:
    """
    Deterministic-enough mock: base price per symbol hash + small noise.
    Replace with HTTP/gRPC client later; keep the same protocol.
    """

    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed)

    async def get_last_prices(self, symbols: Iterable[str]) -> dict[str, float]:
        out: dict[str, float] = {}
        for sym in symbols:
            s = sym.upper()
            base = 50.0 + (hash(s) % 1000) / 10.0
            noise = self._rng.uniform(-0.5, 0.5)
            out[s] = round(base + noise, 4)
        return out
