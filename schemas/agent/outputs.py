"""Structured payloads exchanged between agents (JSON-serializable)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

DecideStreamStage = Literal[
    "coordinator",
    "coordinator_reject",
    "research_stub",
    "risk_stub",
    "market_researcher",
    "risk_advisor",
    "senior_trader",
    "senior_stub",
    "done",
]


class CoordinatorOutput(BaseModel):
    """Coordinator validation and routing plan for the trading graph."""

    valid: bool = Field(description="False stops the pipeline with a coordinator reject.")
    validation_errors: list[str] = Field(default_factory=list)
    normalized_symbol: str = Field(default="", description="Uppercased ticker after validation.")
    listed_exchange: str = Field(
        default="",
        description="Exchange where the ticker is listed (when validated).",
    )
    traded_currency: str = Field(
        default="",
        description="ISO trading currency from market data (e.g. USD, EUR, JPY, GBp).",
    )
    run_market_researcher: bool = Field(
        default=True,
        description="When true, run market_researcher; else use research_stub if risk/senior run.",
    )
    run_risk_advisor: bool = Field(
        default=True,
        description="When true, run risk_advisor; else use risk_stub before senior_trader.",
    )
    run_senior_trader: bool = Field(
        default=True,
        description="When true, run senior_trader for BUY/SELL/HOLD.",
    )
    rationale: str = Field(default="", description="Why these agents were selected or skipped.")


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
    needs_competitive_analysis: bool = Field(
        default=False,
        description="When true, market_researcher invokes competitive_analyser before finishing.",
    )
    competitive: CompetitiveAnalysisOutput | None = Field(
        default=None,
        description="Peer hours/days analysis when market_researcher invoked competitive_analyser.",
    )
    notes: str = Field(default="", description="Concise analyst notes.")


class CompetitiveAnalysisOutput(BaseModel):
    """Structured output from the Competitive Analyser agent."""

    symbol: str
    competitors: list[str] = Field(default_factory=list)
    hours_trend: Literal["bullish", "bearish", "neutral"] = Field(
        description="Competitive landscape bias over the recent hours window.",
    )
    days_trend: Literal["bullish", "bearish", "neutral"] = Field(
        description="Competitive landscape bias over the recent days window.",
    )
    target_hours_change_pct: float = Field(
        description="Target symbol % change over the hours window.",
    )
    target_days_change_pct: float = Field(
        description="Target symbol % change over the days window.",
    )
    peer_hours_change_pct: dict[str, float] = Field(
        default_factory=dict,
        description="Peer symbol to % change over the hours window.",
    )
    peer_days_change_pct: dict[str, float] = Field(
        default_factory=dict,
        description="Peer symbol to % change over the days window.",
    )
    relative_strength_hours: float = Field(
        description="Target hours change minus peer average.",
    )
    relative_strength_days: float = Field(
        description="Target days change minus peer average.",
    )
    competitive_pressure: Literal["low", "moderate", "high"] = Field(
        description="How strongly peers are outperforming the target.",
    )
    notes: str = Field(default="", description="Concise competitive narrative.")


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

    coordinator: CoordinatorOutput
    research: MarketResearchOutput
    risk: RiskAssessmentOutput
    final: FinalTradingDecision


class DecideStreamEvent(BaseModel):
    """One NDJSON line from ``astream_trace`` / ``POST /decide/stream``."""

    stage: DecideStreamStage
    payload: dict[str, Any] = Field(
        description="Stage output, e.g. research, risk, final; ``done`` includes full trace.",
    )
