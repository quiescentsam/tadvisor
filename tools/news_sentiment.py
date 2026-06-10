"""Mock news sentiment tool."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from langchain_core.tools import tool

from config.langfuse_tracing import trace_tool_call

logger = logging.getLogger(__name__)


@tool
def news_sentiment_tool(symbol: str) -> dict[str, Any]:
    """
    Return mock sentiment headlines and a bounded sentiment score.
    """
    logger.debug("news_sentiment_tool symbol=%s", symbol)

    def _run() -> dict[str, Any]:
        h = int(hashlib.md5(symbol.upper().encode()).hexdigest()[:6], 16)
        score = ((h % 200) - 100) / 100.0  # [-1, 1] approx
        headlines = [
            f"{symbol.upper()} flows mixed as macro data digests",
            "Desk notes: positioning light into event risk",
            "Analyst mock: sentiment tool is synthetic only",
        ]
        return {
            "symbol": symbol.upper(),
            "sentiment_score": round(max(-1.0, min(1.0, score)), 3),
            "headlines": headlines,
        }

    return trace_tool_call("news_sentiment", {"symbol": symbol}, _run)
