"""Map validated portfolio config + ledger snapshot to agent `PortfolioState`."""

from __future__ import annotations

from schemas.agent_outputs import PortfolioState
from schemas.portfolio_config import PortfolioConfigRoot

from portfolio.ledger import PortfolioLedger


def config_to_portfolio_state(
    config: PortfolioConfigRoot,
    ledger: PortfolioLedger,
    symbol: str,
) -> PortfolioState:
    pos = ledger.positions.get(symbol)
    qty = float(pos["quantity"]) if pos else 0.0
    avg = float(pos["avg_entry_price"]) if pos and pos.get("avg_entry_price") is not None else None
    return PortfolioState(
        equity=max(ledger.equity, 1e-9),
        cash=max(ledger.cash, 0.0),
        symbol=symbol,
        position_quantity=qty,
        avg_entry_price=avg,
        max_position_fraction=config.max_position_fraction_from_sizing(),
        risk_budget_fraction=config.risk_budget_fraction(),
    )
