"""Mock peer universe and short-horizon performance for competitive analysis."""

from __future__ import annotations

import hashlib
import logging
from typing import Any

from langchain_core.tools import tool

from config.langfuse_tracing import trace_tool_call
from tools.market_data import market_data_tool

logger = logging.getLogger(__name__)

# Known peer sets (bare symbols). Unknown symbols get deterministic synthetic peers.
_PEER_MAP: dict[str, list[str]] = {
    "AAPL": ["MSFT", "GOOGL", "META", "AMZN"],
    "MSFT": ["AAPL", "GOOGL", "META", "ORCL"],
    "GOOGL": ["AAPL", "MSFT", "META", "AMZN"],
    "META": ["AAPL", "MSFT", "GOOGL", "SNAP"],
    "AMZN": ["AAPL", "MSFT", "GOOGL", "WMT"],
    "TSLA": ["F", "GM", "RIVN", "NIO"],
    "NVDA": ["AMD", "INTC", "AVGO", "QCOM"],
    "JPM": ["BAC", "C", "WFC", "GS"],
    "VOD": ["T", "TMUS", "VZ", "BT"],
    "BMW": ["MBG", "VOW3", "RACE", "STLA"],
}


def resolve_peer_symbols(symbol: str, *, limit: int = 4) -> list[str]:
    """Return competitor tickers for ``symbol`` (same suffix when qualified)."""
    raw = (symbol or "").strip().upper()
    if not raw:
        return []
    base = raw.split(".")[0]
    suffix = raw[len(base) :] if "." in raw else ""
    mapped = _PEER_MAP.get(base)
    if mapped:
        return [f"{peer}{suffix}" if suffix and "." not in peer else peer for peer in mapped[:limit]]
    seed = int(hashlib.sha256(base.encode()).hexdigest()[:8], 16)
    synthetic: list[str] = []
    for i in range(limit):
        token = hashlib.md5(f"{base}-peer-{i}-{seed}".encode()).hexdigest()[:4].upper()
        synthetic.append(f"{base[:2]}{token}{suffix}")
    return synthetic


def _pct_change(bars: list[dict[str, Any]]) -> float:
    if len(bars) < 2:
        return 0.0
    start = float(bars[0]["open"])
    end = float(bars[-1]["close"])
    if start == 0:
        return 0.0
    return round((end - start) / start * 100.0, 4)


def _symbol_performance(symbol: str, *, hours_bars: int, days_bars: int) -> dict[str, Any]:
    hours_md = market_data_tool.invoke({"symbol": symbol, "bars": hours_bars})
    days_md = market_data_tool.invoke({"symbol": symbol, "bars": days_bars})
    hours_list = hours_md.get("bars") or []
    days_list = days_md.get("bars") or []
    return {
        "symbol": symbol.upper(),
        "hours_change_pct": _pct_change(hours_list),
        "days_change_pct": _pct_change(days_list),
        "hours_bars": len(hours_list),
        "days_bars": len(days_list),
    }


@tool
def competitor_analysis_tool(
    symbol: str,
    peers: list[str] | None = None,
    hours_bars: int = 12,
    days_bars: int = 48,
) -> dict[str, Any]:
    """
    Return recent hours/days price change for ``symbol`` and its competitors.

    Uses deterministic mock OHLCV (no live network). ``hours_bars`` and
    ``days_bars`` control the lookback windows on 5-minute mock candles.
    """
    sym = (symbol or "").strip().upper()
    peer_list = peers or resolve_peer_symbols(sym)
    logger.debug(
        "competitor_analysis_tool symbol=%s peers=%s hours_bars=%s days_bars=%s",
        sym,
        peer_list,
        hours_bars,
        days_bars,
    )

    def _run() -> dict[str, Any]:
        target = _symbol_performance(sym, hours_bars=hours_bars, days_bars=days_bars)
        peer_rows = [
            _symbol_performance(peer, hours_bars=hours_bars, days_bars=days_bars)
            for peer in peer_list
        ]
        return {
            "symbol": sym,
            "competitors": peer_list,
            "target": target,
            "peers": peer_rows,
            "hours_bars": hours_bars,
            "days_bars": days_bars,
        }

    return trace_tool_call(
        "competitor_analysis",
        {
            "symbol": sym,
            "peers": peer_list,
            "hours_bars": hours_bars,
            "days_bars": days_bars,
        },
        _run,
    )
