"""Production-style runtime models: book state, executed trades, execution outcomes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

from schemas.portfolio.status import PositionSnapshot, TradeRecord


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class OpenOrder(BaseModel):
    """Placeholder for broker open orders (mock: typically empty)."""

    order_id: str
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: float
    order_type: Literal["market", "limit"] = "market"
    limit_price: float | None = None
    status: Literal["working", "partially_filled", "cancelled"] = "working"
    ts: str = Field(default_factory=_utc_now)


class PortfolioBookState(BaseModel):
    """
    Authoritative book snapshot after marking and optional execution.
    Distinct from agent `PortfolioState` (single-symbol view for LLM tools).
    """

    portfolio_id: str
    portfolio_name: str
    correlation_id: str
    as_of_ts: str = Field(default_factory=_utc_now)
    cash: float
    equity: float
    peak_equity: float
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    fees_paid: float = 0.0
    drawdown: float = Field(ge=0.0, le=1.0)
    positions: dict[str, PositionSnapshot] = Field(default_factory=dict)
    open_orders: list[OpenOrder] = Field(default_factory=list)
    trade_history_tail: list[TradeRecord] = Field(
        default_factory=list,
        description="Recent closed trades (tail window).",
    )
    last_execution_ts: str | None = Field(
        default=None,
        description="UTC ISO timestamp of last completed trade cycle.",
    )


class Trade(BaseModel):
    """One fill or attempted fill, auditable with run correlation."""

    trade_id: str
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: float
    price: float
    fees: float = 0.0
    correlation_id: str
    run_window_id: str
    ts: str = Field(default_factory=_utc_now)
    status: Literal["filled", "rejected", "skipped_dry_run", "cancelled", "working"] = "filled"
    metadata: dict[str, Any] = Field(default_factory=dict)


class ExecutionResult(BaseModel):
    """Outcome of applying a decision for one symbol in one cycle."""

    symbol: str
    requested_decision: Literal["BUY", "SELL", "HOLD"]
    effective_decision: Literal["BUY", "SELL", "HOLD"]
    success: bool
    dry_run: bool
    correlation_id: str
    run_window_id: str
    message: str = ""
    slippage_bps_applied: float = 0.0
    commission_bps_applied: float = 0.0
    trade: Trade | None = None
    constraint_violations: list[str] = Field(default_factory=list)


class TradeCycleSummary(BaseModel):
    """Aggregated result for monitoring APIs after one hourly (or manual) cycle."""

    portfolio_id: str
    portfolio_name: str
    correlation_id: str
    run_window_id: str
    dry_run: bool
    started_at: str
    completed_at: str = Field(default_factory=_utc_now)
    symbols_evaluated: int = 0
    trades_executed: int = 0
    executions: list[ExecutionResult] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    skipped_idempotent: bool = False
