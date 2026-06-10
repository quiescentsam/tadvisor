"""Mock risk metrics tool."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from langchain_core.tools import tool

from config.langfuse_tracing import trace_tool_call

logger = logging.getLogger(__name__)


@tool
def risk_calculator_tool(
    symbol: str,
    position_quantity: float = 0.0,
    equity: float = 1_000_000.0,
) -> dict[str, Any]:
    """
    Return mock volatility and drawdown estimates derived from symbol hash.
    """
    logger.debug(
        "risk_calculator_tool symbol=%s qty=%s equity=%s",
        symbol,
        position_quantity,
        equity,
    )

    def _run() -> dict[str, Any]:
        h = int(hashlib.sha1(symbol.upper().encode()).hexdigest()[:8], 16)
        vol = 0.12 + (h % 100) / 500.0  # ~0.12 - 0.32
        dd = ((h >> 3) % 50) / 1000.0  # up to 5%
        notional = abs(position_quantity) * 100.0  # mock px
        leverage_proxy = notional / max(equity, 1.0)
        return {
            "symbol": symbol.upper(),
            "volatility_annualized": round(vol, 4),
            "drawdown_proxy": round(dd, 4),
            "leverage_proxy": round(leverage_proxy, 4),
        }

    return trace_tool_call(
        "risk_calculator",
        {
            "symbol": symbol,
            "position_quantity": position_quantity,
            "equity": equity,
        },
        _run,
    )
