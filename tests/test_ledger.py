"""Ledger cash / equity accounting (no LLM)."""

from __future__ import annotations

from portfolio.ledger import PortfolioLedger
from schemas.portfolio_config import PortfolioConfigRoot


def _cfg() -> PortfolioConfigRoot:
    return PortfolioConfigRoot.model_validate(
        {
            "schema_version": 1,
            "portfolio_name": "Unit",
            "portfolio_id": "unit_pf",
            "list_of_assets": ["AAA"],
            "initial_capital": 100_000.0,
            "position_sizing_strategy": {"type": "fixed_percentage", "fraction": 0.5},
            "risk_tolerance": "medium",
            "max_drawdown_threshold": 0.15,
            "trade_frequency": "daily",
            "rebalancing_frequency": "none",
            "max_positions_allowed": 5,
            "leverage": {"enabled": False, "ratio": 1.0},
        }
    )


def test_buy_reduces_cash_increases_equity_exposure() -> None:
    cfg = _cfg()
    led = PortfolioLedger.from_config(cfg)
    led.apply_decision(symbol="AAA", decision="BUY", price=100.0, _step=0, config=cfg)
    led.mark_to_market({"AAA": 100.0})
    assert led.cash < 100_000.0
    assert led.positions["AAA"]["quantity"] > 0


def test_sell_flat_closes_position() -> None:
    cfg = _cfg()
    led = PortfolioLedger.from_config(cfg)
    led.apply_decision(symbol="AAA", decision="BUY", price=100.0, _step=0, config=cfg)
    led.apply_decision(symbol="AAA", decision="SELL", price=100.0, _step=1, config=cfg)
    led.mark_to_market({"AAA": 100.0})
    assert abs(led.positions["AAA"]["quantity"]) < 1e-9
