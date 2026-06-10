"""Mock OHLCV market data tool."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta
from typing import Any

from langchain_core.tools import tool

from config.langfuse_tracing import trace_tool_call

logger = logging.getLogger(__name__)


def _seed_from_symbol(symbol: str) -> int:
    digest = hashlib.sha256(symbol.upper().encode()).hexdigest()
    return int(digest[:8], 16)


@tool
def market_data_tool(symbol: str, bars: int = 12) -> dict[str, Any]:
    """
    Return deterministic mock OHLCV candles for `symbol`.
    No external network calls.
    """
    logger.debug("market_data_tool symbol=%s bars=%s", symbol, bars)

    def _run() -> dict[str, Any]:
        seed = _seed_from_symbol(symbol)
        base = 100.0 + (seed % 500) / 10.0
        out: list[dict[str, Any]] = []
        t0 = datetime(2026, 1, 1, 14, 30)
        price = base
        for i in range(bars):
            drift = ((seed >> (i % 16)) & 0xFF) / 10000.0 - 0.01
            o = price
            h = o * (1.0 + abs(drift) + 0.002)
            l = o * (1.0 - abs(drift) - 0.002)
            c = o * (1.0 + drift)
            vol = float(1_000_000 + (seed ^ i) % 250_000)
            ts = (t0 + timedelta(minutes=5 * i)).isoformat() + "Z"
            out.append(
                {
                    "ts": ts,
                    "open": round(o, 4),
                    "high": round(h, 4),
                    "low": round(l, 4),
                    "close": round(c, 4),
                    "volume": round(vol, 2),
                }
            )
            price = c
        return {"symbol": symbol.upper(), "interval": "5m", "bars": out}

    return trace_tool_call("market_data", {"symbol": symbol, "bars": bars}, _run)
