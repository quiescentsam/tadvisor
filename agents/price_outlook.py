"""Build stock value outlook for FinalTradingDecision (mock / stub paths)."""

from __future__ import annotations

from typing import Literal

from schemas.agent.outputs import MarketResearchOutput, StockValueOutlook, ValueWithConfidence
from tools.market_data import market_data_tool

_HORIZON_DAYS = (7, 30, 90, 365)
_CONFIDENCE_SCALE = {7: 1.0, 30: 0.92, 90: 0.82, 365: 0.62}


def _resolve_current_price(symbol: str, research: MarketResearchOutput | None) -> float:
    if research is not None and research.recent_bars:
        return float(research.recent_bars[-1].close)
    md = market_data_tool.invoke({"symbol": symbol})
    bars = md.get("bars") or []
    if bars:
        return float(bars[-1]["close"])
    return 100.0


def build_price_outlook(
    symbol: str,
    *,
    research: MarketResearchOutput | None = None,
    trend: Literal["bullish", "bearish", "neutral"] = "neutral",
    sentiment_score: float = 0.0,
    base_confidence: float = 0.55,
) -> StockValueOutlook:
    """Deterministic outlook from research trend/sentiment and mock market data."""
    if research is not None:
        trend = research.trend
        sentiment_score = research.sentiment_score

    current = _resolve_current_price(symbol, research)
    drift_by_trend = {"bullish": 0.002, "bearish": -0.002, "neutral": 0.0}
    daily_drift = drift_by_trend.get(trend, 0.0) + sentiment_score * 0.001

    current_conf = max(0.5, min(0.95, base_confidence + 0.15))
    forecasts: dict[str, ValueWithConfidence] = {
        "current": ValueWithConfidence(value=round(current, 4), confidence=round(current_conf, 3)),
    }
    for days in _HORIZON_DAYS:
        expected = current * (1.0 + daily_drift * days)
        conf = max(0.1, min(1.0, base_confidence * _CONFIDENCE_SCALE[days]))
        forecasts[f"day_{days}"] = ValueWithConfidence(
            value=round(expected, 4),
            confidence=round(conf, 3),
        )

    return StockValueOutlook(
        current=forecasts["current"],
        day_7=forecasts["day_7"],
        day_30=forecasts["day_30"],
        day_90=forecasts["day_90"],
        day_365=forecasts["day_365"],
    )
