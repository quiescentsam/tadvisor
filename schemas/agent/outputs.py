"""Structured payloads exchanged between agents (JSON-serializable)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class OHLCVBar(BaseModel):
    """Single candle for context in research output."""

    ts: str
    open: float
    high: float
    low: float
    close: float
    volume: float


class MarketResearchOutput(BaseModel):
    """Structured output from the Market Researcher agent."""

    symbol: str
    trend: Literal["bullish", "bearish", "neutral"] = Field(
        description="Inferred directional bias from tools.",
    )
    technical_signals: list[str] = Field(
        default_factory=list,
        description="Short labels, e.g. RSI oversold, MACD cross.",
    )
    sentiment_score: float = Field(
        ge=-1.0,
        le=1.0,
        description="Aggregated news sentiment in [-1, 1].",
    )
    key_levels: dict[str, float] = Field(
        default_factory=dict,
        description="Optional support/resistance hints.",
    )
    recent_bars: list[OHLCVBar] = Field(
        default_factory=list,
        description="Subset of OHLCV used in analysis.",
    )
    notes: str = Field(default="", description="Concise analyst notes.")


class RiskFlags(BaseModel):
    """Discrete risk flags from the Risk Advisor."""

    breach_max_position: bool = False
    high_volatility: bool = False
    elevated_drawdown: bool = False


class RiskAssessmentOutput(BaseModel):
    """Structured output from the Risk Advisor agent."""

    max_allowed_size_fraction: float = Field(
        ge=0.0,
        le=1.0,
        description="Cap on new exposure as fraction of equity.",
    )
    recommended_size_fraction: float = Field(
        ge=0.0,
        le=1.0,
        description="Suggested size after volatility and drawdown haircuts.",
    )
    volatility_estimate: float = Field(ge=0.0, description="Annualized vol proxy.")
    drawdown_estimate: float = Field(ge=0.0, le=1.0, description="Current DD proxy [0,1].")
    flags: RiskFlags = Field(default_factory=RiskFlags)
    safe_to_trade: bool = Field(
        description="False means advisor would block or strongly discourage new risk.",
    )
    rationale: str = Field(description="Short risk narrative for the senior trader.")


class PortfolioState(BaseModel):
    """Portfolio snapshot passed into risk and senior trader logic."""

    equity: float = Field(gt=0.0)
    cash: float = Field(ge=0.0)
    symbol: str
    position_quantity: float = Field(default=0.0)
    avg_entry_price: float | None = None
    max_position_fraction: float = Field(default=0.2, ge=0.0, le=1.0)
    risk_budget_fraction: float = Field(default=0.05, ge=0.0, le=1.0)


class FinalTradingDecision(BaseModel):
    """End-to-end decision returned by the agent pipeline / Senior Trader."""

    decision: Literal["BUY", "SELL", "HOLD"]
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str
    risk_summary: str
    market_summary: str


class OrchestratorContext(BaseModel):
    """Typed bundle flowing through the agent pipeline (optional helper)."""

    symbol: str
    portfolio: PortfolioState


class OrchestratorTrace(BaseModel):
    """Full agent chain output for logging, tests, and portfolio status."""

    research: MarketResearchOutput
    risk: RiskAssessmentOutput
    final: FinalTradingDecision
