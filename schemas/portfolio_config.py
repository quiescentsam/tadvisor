"""YAML-backed portfolio policy models (validated with Pydantic)."""

from __future__ import annotations

import re
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

TickerStr = Annotated[str, Field(min_length=1, max_length=16)]


def _slug(s: str) -> str:
    x = re.sub(r"[^a-zA-Z0-9]+", "_", s.strip()).strip("_").lower()
    return x or "portfolio"


class TransactionCosts(BaseModel):
    commission_bps: float = Field(default=0.0, ge=0.0)
    slippage_bps: float = Field(default=0.0, ge=0.0)


class VolatilityAssumptions(BaseModel):
    annualized_override: float | None = Field(default=None, ge=0.0)
    stochastic_vol: bool = False


class LiquidityConstraints(BaseModel):
    max_participation_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    min_avg_daily_volume_usd: float = Field(default=0.0, ge=0.0)


class SectorConstraints(BaseModel):
    max_sector_weight: dict[str, float] = Field(default_factory=dict)
    banned_sectors: list[str] = Field(default_factory=list)

    @field_validator("max_sector_weight")
    @classmethod
    def weights_in_unit_interval(cls, v: dict[str, float]) -> dict[str, float]:
        for sector, w in v.items():
            if w < 0 or w > 1.0:
                raise ValueError(f"max_sector_weight[{sector}] must be in [0, 1]")
        return v


class LeverageConfig(BaseModel):
    enabled: bool = False
    ratio: float = Field(default=1.0, ge=1.0)

    @model_validator(mode="after")
    def ratio_when_disabled(self) -> LeverageConfig:
        if not self.enabled and self.ratio != 1.0:
            object.__setattr__(self, "ratio", 1.0)
        return self


class FixedPercentageSizing(BaseModel):
    type: Literal["fixed_percentage"] = "fixed_percentage"
    fraction: float = Field(gt=0.0, le=1.0)


class VolatilityBasedSizing(BaseModel):
    type: Literal["volatility_based"] = "volatility_based"
    target_vol: float = Field(gt=0.0, le=2.0)
    lookback_bars: int = Field(default=20, ge=1, le=500)


class EqualWeightSizing(BaseModel):
    type: Literal["equal_weight"] = "equal_weight"


PositionSizingStrategy = Annotated[
    FixedPercentageSizing | VolatilityBasedSizing | EqualWeightSizing,
    Field(discriminator="type"),
]


class StopLossTrailing(BaseModel):
    kind: Literal["trailing_percent"] = "trailing_percent"
    value: float = Field(gt=0.0, lt=1.0)


class StopLossFixed(BaseModel):
    kind: Literal["fixed_percent"] = "fixed_percent"
    value: float = Field(gt=0.0, lt=1.0)


class StopLossAtr(BaseModel):
    kind: Literal["atr_multiple"] = "atr_multiple"
    multiple: float = Field(gt=0.0)
    atr_period: int = Field(default=14, ge=1, le=200)


StopLossRule = Annotated[
    StopLossTrailing | StopLossFixed | StopLossAtr,
    Field(discriminator="kind"),
]


class TakeProfitFixed(BaseModel):
    kind: Literal["fixed_percent"] = "fixed_percent"
    value: float = Field(gt=0.0, lt=10.0)


TakeProfitRule = TakeProfitFixed


TradeFrequency = Literal["intraday", "hourly", "daily", "weekly", "event_driven"]
RebalanceFrequency = Literal["none", "daily", "weekly", "monthly", "on_signal"]
MarketRegime = Literal["bull", "bear", "sideways"]


class CustomSignals(BaseModel):
    technical_indicators: list[str] = Field(default_factory=list)
    sentiment: list[str] = Field(default_factory=list)
    external_models: list[str] = Field(default_factory=list)


class ExecutionSchedule(BaseModel):
    """Optional per-portfolio scheduler hints (used by `workflow` package)."""

    interval_seconds: int = Field(default=3600, ge=60, le=604800)
    dry_run: bool = False
    jitter_seconds: int = Field(default=0, ge=0, le=600)
    enabled: bool = True


class PortfolioConfigAdvanced(BaseModel):
    transaction_costs: TransactionCosts = Field(default_factory=TransactionCosts)
    market_regime: MarketRegime | None = None
    volatility_assumptions: VolatilityAssumptions = Field(default_factory=VolatilityAssumptions)
    liquidity_constraints: LiquidityConstraints = Field(default_factory=LiquidityConstraints)
    short_selling_allowed: bool = False
    hedging_strategies: list[str] = Field(default_factory=list)
    macro_signals: list[str] = Field(default_factory=list)
    custom_signals: CustomSignals = Field(default_factory=CustomSignals)


class PortfolioConfigRoot(BaseModel):
    """Root document for one portfolio YAML file."""

    model_config = {"extra": "forbid"}

    schema_version: Literal[1] = 1
    portfolio_id: str | None = Field(
        default=None,
        description="Stable id; defaults to slug of portfolio_name.",
    )
    portfolio_name: str = Field(min_length=1, max_length=256)
    list_of_assets: list[TickerStr] = Field(min_length=1)
    initial_capital: float = Field(gt=0.0)
    position_sizing_strategy: PositionSizingStrategy
    risk_tolerance: Literal["low", "medium", "high"] | Annotated[float, Field(ge=0.0, le=1.0)]
    max_drawdown_threshold: float = Field(gt=0.0, le=1.0)
    stop_loss_rules: list[StopLossRule] = Field(default_factory=list)
    take_profit_rules: list[TakeProfitRule] = Field(default_factory=list)
    trade_frequency: TradeFrequency
    rebalancing_frequency: RebalanceFrequency
    sector_constraints: SectorConstraints = Field(default_factory=SectorConstraints)
    max_positions_allowed: int = Field(ge=1, le=500)
    leverage: LeverageConfig = Field(default_factory=LeverageConfig)
    advanced: PortfolioConfigAdvanced = Field(default_factory=PortfolioConfigAdvanced)
    execution_schedule: ExecutionSchedule | None = Field(
        default=None,
        description="If set, overrides default global interval for this portfolio's jobs.",
    )

    @model_validator(mode="after")
    def default_portfolio_id(self) -> PortfolioConfigRoot:
        if self.portfolio_id is None:
            object.__setattr__(self, "portfolio_id", _slug(self.portfolio_name))
        return self

    @model_validator(mode="after")
    def positions_vs_universe(self) -> PortfolioConfigRoot:
        if self.max_positions_allowed < len(self.list_of_assets):
            # Allow concentrated portfolios; only enforce max cap elsewhere at runtime.
            pass
        return self

    def resolved_portfolio_id(self) -> str:
        assert self.portfolio_id is not None
        return self.portfolio_id

    def risk_budget_fraction(self) -> float:
        """Map config band to orchestrator `PortfolioState.risk_budget_fraction`."""
        if isinstance(self.risk_tolerance, float):
            return float(self.risk_tolerance)
        return {"low": 0.03, "medium": 0.05, "high": 0.10}[self.risk_tolerance]

    def max_position_fraction_from_sizing(self) -> float:
        s = self.position_sizing_strategy
        if isinstance(s, FixedPercentageSizing):
            return s.fraction
        if isinstance(s, VolatilityBasedSizing):
            # Coarse proxy until vol engine is wired
            return min(0.25, max(0.05, s.target_vol))
        if isinstance(s, EqualWeightSizing):
            n = max(1, len(self.list_of_assets))
            return min(1.0, 1.0 / n)
        raise NotImplementedError
