"""Structured payloads exchanged between agents (JSON-serializable)."""

from __future__ import annotations

from typing import Any, Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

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


def _percent_to_fraction(value: Any, *, max_fraction: float | None = None) -> float:
    """Normalize LLM outputs that use 0–100 instead of 0–1."""
    x = float(value)
    if x > 1.0:
        x /= 100.0
    if max_fraction is not None:
        x = min(x, max_fraction)
    return max(x, 0.0)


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
    volatility_estimate: float = Field(
        ge=0.0,
        description="Annualized volatility as a decimal fraction (e.g. 0.15 = 15%), not percent.",
    )
    drawdown_estimate: float = Field(
        ge=0.0,
        le=1.0,
        description="Current drawdown as a decimal fraction in [0,1] (e.g. 0.10 = 10%), not percent.",
    )
    flags: RiskFlags = Field(default_factory=RiskFlags)
    safe_to_trade: bool = Field(
        description="False means advisor would block or strongly discourage new risk.",
    )
    rationale: str = Field(description="Short risk narrative for the senior trader.")

    @staticmethod
    def _percent_to_fraction(value: Any, *, max_fraction: float | None = None) -> float:
        return _percent_to_fraction(value, max_fraction=max_fraction)

    @field_validator("drawdown_estimate", mode="before")
    @classmethod
    def _normalize_drawdown(cls, value: Any) -> float:
        return cls._percent_to_fraction(value, max_fraction=1.0)

    @field_validator("volatility_estimate", mode="before")
    @classmethod
    def _normalize_volatility(cls, value: Any) -> float:
        return cls._percent_to_fraction(value)


class PortfolioState(BaseModel):
    """Portfolio snapshot passed into risk and senior trader logic."""

    equity: float = Field(gt=0.0)
    cash: float = Field(ge=0.0)
    symbol: str
    position_quantity: float = Field(default=0.0)
    avg_entry_price: float | None = None
    max_position_fraction: float = Field(default=0.2, ge=0.0, le=1.0)
    risk_budget_fraction: float = Field(default=0.05, ge=0.0, le=1.0)


class ValueWithConfidence(BaseModel):
    """A price level, percent change vs current, and confidence in that estimate."""

    value: float = Field(description="Current or expected stock price in traded currency.")
    percent_change: float = Field(
        default=0.0,
        description="Percent change vs current price (0 for current; e.g. 5.5 = +5.5%).",
    )
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence in this price estimate.")

    @field_validator("confidence", mode="before")
    @classmethod
    def _normalize_confidence(cls, value: Any) -> float:
        return _percent_to_fraction(value, max_fraction=1.0)


class StockValueOutlook(BaseModel):
    """Current price and forward expected values with per-horizon confidence."""

    current: ValueWithConfidence = Field(description="Latest observed or inferred price.")
    day_7: ValueWithConfidence = Field(description="Expected price in 7 calendar days.")
    day_30: ValueWithConfidence = Field(description="Expected price in 30 calendar days.")
    day_90: ValueWithConfidence = Field(description="Expected price in 90 calendar days.")
    day_365: ValueWithConfidence = Field(description="Expected price in 365 calendar days.")

    @model_validator(mode="after")
    def _sync_percent_change(self) -> Self:
        base = self.current.value
        if base <= 0:
            return self

        for name, is_current in (
            ("current", True),
            ("day_7", False),
            ("day_30", False),
            ("day_90", False),
            ("day_365", False),
        ):
            entry = getattr(self, name)
            pct = (
                0.0
                if is_current
                else round(((entry.value - base) / base) * 100.0, 2)
            )
            object.__setattr__(self, name, entry.model_copy(update={"percent_change": pct}))
        return self


class FinalTradingDecision(BaseModel):
    """End-to-end decision returned by the agent pipeline / Senior Trader."""

    decision: Literal["BUY", "SELL", "HOLD"]
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str
    risk_summary: str
    market_summary: str
    price_outlook: StockValueOutlook = Field(
        description="Current and forward expected stock values with confidence per horizon.",
    )

    @field_validator("confidence", mode="before")
    @classmethod
    def _normalize_confidence(cls, value: Any) -> float:
        return _percent_to_fraction(value, max_fraction=1.0)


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
