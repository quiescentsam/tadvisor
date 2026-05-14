"""Read APIs for monitoring: status, last run, trade history."""

from __future__ import annotations

from schemas.portfolio.status import TradeRecord
from schemas.workflow.runtime import PortfolioBookState, TradeCycleSummary

from portfolio.book import PortfolioLedger

from portfolio.workflow.registry import TradingWorkflowRegistry


def get_portfolio_status(
    registry: TradingWorkflowRegistry,
    portfolio_id: str,
    prices: dict[str, float],
    *,
    correlation_id: str | None = None,
) -> PortfolioBookState:
    """Merge ledger mark-to-market with book-level metadata."""
    ent = registry.get_sync(portfolio_id)
    ledger: PortfolioLedger = ent.ledger
    cfg = ent.config
    st = ledger.to_status(cfg, prices)
    cid = correlation_id or ent.last_correlation_id or ""
    return PortfolioBookState(
        portfolio_id=st.portfolio_id,
        portfolio_name=st.portfolio_name,
        correlation_id=cid,
        as_of_ts=st.as_of_ts,
        cash=st.cash,
        equity=st.equity,
        peak_equity=st.peak_equity,
        realized_pnl=st.realized_pnl,
        unrealized_pnl=st.unrealized_pnl,
        fees_paid=st.fees_paid,
        drawdown=st.drawdown,
        positions=st.positions,
        open_orders=[],
        trade_history_tail=list(st.historical_trades)[-50:],
        last_execution_ts=ent.last_execution_ts,
    )


def get_last_run_summary(
    registry: TradingWorkflowRegistry,
    portfolio_id: str,
) -> TradeCycleSummary | None:
    return registry.get_sync(portfolio_id).last_summary


def get_trade_history(
    registry: TradingWorkflowRegistry,
    portfolio_id: str,
    *,
    limit: int = 200,
) -> list[TradeRecord]:
    """Recent fills from the ledger (newest at end)."""
    ent = registry.get_sync(portfolio_id)
    trades = list(ent.ledger.historical_trades)
    return trades[-limit:]
