"""HTTP request / response models for the API layer."""

from __future__ import annotations

from pydantic import BaseModel, Field


class PortfolioRequest(BaseModel):
    """Request body mirroring `PortfolioState` fields."""

    equity: float = Field(gt=0)
    cash: float = Field(ge=0)
    symbol: str
    position_quantity: float = 0.0
    avg_entry_price: float | None = None
    max_position_fraction: float = Field(default=0.2, ge=0.0, le=1.0)
    risk_budget_fraction: float = Field(default=0.05, ge=0.0, le=1.0)


class LoadPortfolioRequest(BaseModel):
    yaml_path: str = Field(description="Absolute or workspace-relative path to portfolio YAML.")


class PricesBody(BaseModel):
    prices: dict[str, float] = Field(default_factory=dict)
    reset: bool = False


class ComparePortfoliosBody(BaseModel):
    portfolio_ids: list[str]
    prices: dict[str, float] = Field(default_factory=dict)
    metric: str = "max_drawdown"
