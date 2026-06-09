"""Runtime portfolio status snapshots (ledger + agent history)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


class PositionSnapshot(BaseModel):
    symbol: str
    quantity: float
    avg_entry_price: float | None = None
    sector: str | None = None
    market_value: float = 0.0
    unrealized_pnl: float = 0.0
    updated_at: str | None = Field(
        default=None,
        description="UTC ISO time of last trade-run stamp or position-changing fill.",
    )


class TradeRecord(BaseModel):
    trade_id: str
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: float
    price: float
    fees: float = 0.0
    ts: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    status: Literal["filled", "cancelled", "working"] = "filled"


class AgentDecisionRecord(BaseModel):
    """One full agent pipeline pass for a symbol."""

    step: int
    symbol: str
    research: dict[str, Any] = Field(default_factory=dict)
    competitive: dict[str, Any] = Field(default_factory=dict)
    risk: dict[str, Any] = Field(default_factory=dict)
    trader: dict[str, Any] = Field(default_factory=dict)
    ts: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class PortfolioStatus(BaseModel):
    """Independent live status for one portfolio."""

    portfolio_id: str
    portfolio_name: str
    as_of_ts: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    cash: float
    margin_used: float = 0.0
    equity: float
    peak_equity: float
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    fees_paid: float = 0.0
    drawdown: float = Field(ge=0.0, le=1.0, description="Current drawdown from peak [0,1].")
    positions: dict[str, PositionSnapshot] = Field(default_factory=dict)
    active_trades: list[TradeRecord] = Field(default_factory=list)
    historical_trades: list[TradeRecord] = Field(default_factory=list)
    agent_decisions: list[AgentDecisionRecord] = Field(default_factory=list)
