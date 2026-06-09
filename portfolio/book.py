"""Executable portfolio book: cash, positions, PnL, and agent decision log."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from schemas.agent.outputs import OrchestratorTrace
from schemas.portfolio.config import PortfolioConfigRoot
from schemas.portfolio.status import (
    AgentDecisionRecord,
    PortfolioStatus,
    PositionSnapshot,
    TradeRecord,
)


@dataclass
class PortfolioLedger:
    """Simplified cash equity simulator (educational, not broker-grade)."""

    portfolio_id: str
    portfolio_name: str
    cash: float
    positions: dict[str, dict[str, Any]] = field(default_factory=dict)
    realized_pnl: float = 0.0
    fees_paid: float = 0.0
    peak_equity: float = 0.0
    historical_trades: list[TradeRecord] = field(default_factory=list)
    active_trades: list[TradeRecord] = field(default_factory=list)
    agent_decisions: list[AgentDecisionRecord] = field(default_factory=list)
    _trade_seq: int = 0

    def stamp_positions_after_cycle(
        self,
        symbols: list[str],
        prices: dict[str, float],
        *,
        cycle_ts_iso: str,
    ) -> None:
        """
        After a trade-run cycle: refresh mark prices and set `updated_at` on each universe symbol
        (including flat symbols) so CSV / history reflect the last evaluation time.
        """
        for sym in symbols:
            pos = self.positions.setdefault(sym, {"quantity": 0.0, "avg_entry_price": None})
            px = prices.get(sym)
            if px is None:
                px = prices.get(sym.upper())
            if px is not None:
                pos["mark_price"] = float(px)
            pos["updated_at"] = cycle_ts_iso

    @classmethod
    def from_config(cls, config: PortfolioConfigRoot) -> PortfolioLedger:
        pid = config.resolved_portfolio_id()
        cap = float(config.initial_capital)
        return cls(
            portfolio_id=pid,
            portfolio_name=config.portfolio_name,
            cash=cap,
            peak_equity=cap,
        )

    @property
    def equity(self) -> float:
        return self.cash + self._positions_market_value()

    def _positions_market_value(self, prices: dict[str, float] | None = None) -> float:
        total = 0.0
        for sym, pos in self.positions.items():
            qty = float(pos["quantity"])
            if qty == 0:
                continue
            if prices is not None and sym in prices:
                px = float(prices[sym])
            else:
                px = float(pos.get("mark_price") or pos.get("avg_entry_price") or 0.0)
            total += qty * px
        return total

    def mark_to_market(self, prices: dict[str, float]) -> None:
        for sym, pos in self.positions.items():
            if sym in prices:
                pos["mark_price"] = float(prices[sym])
        eq = self.equity
        self.peak_equity = max(self.peak_equity, eq)

    def drawdown(self) -> float:
        if self.peak_equity <= 0:
            return 0.0
        return max(0.0, 1.0 - self.equity / self.peak_equity)

    def unrealized_pnl(self, prices: dict[str, float]) -> float:
        u = 0.0
        for sym, pos in self.positions.items():
            qty = float(pos["quantity"])
            if qty == 0:
                continue
            px = float(prices.get(sym, pos.get("mark_price") or 0.0))
            avg = pos.get("avg_entry_price")
            if avg is None:
                continue
            u += qty * (px - float(avg))
        return u

    def _costs(self, config: PortfolioConfigRoot, notional: float) -> float:
        tc = config.advanced.transaction_costs
        bps = float(tc.commission_bps + tc.slippage_bps)
        return abs(notional) * bps / 10_000.0

    def _next_trade_id(self) -> str:
        self._trade_seq += 1
        return f"{self.portfolio_id}-{self._trade_seq}-{uuid.uuid4().hex[:8]}"

    def record_trace(self, step: int, symbol: str, trace: OrchestratorTrace) -> None:
        self.agent_decisions.append(
            AgentDecisionRecord(
                step=step,
                symbol=symbol,
                research=trace.research.model_dump(mode="json"),
                competitive=trace.research.competitive.model_dump(mode="json")
                if trace.research.competitive
                else {},
                risk=trace.risk.model_dump(mode="json"),
                trader=trace.final.model_dump(mode="json"),
            )
        )

    def apply_decision(
        self,
        *,
        symbol: str,
        decision: Literal["BUY", "SELL", "HOLD"],
        price: float,
        _step: int,
        config: PortfolioConfigRoot,
    ) -> None:
        if decision == "HOLD" or price <= 0:
            return

        lev = config.leverage.ratio if config.leverage.enabled else 1.0
        max_frac = config.max_position_fraction_from_sizing()
        tc_slip = config.advanced.transaction_costs.slippage_bps / 10_000.0

        pos = self.positions.setdefault(symbol, {"quantity": 0.0, "avg_entry_price": None})

        def _touch_position() -> None:
            pos["updated_at"] = datetime.now(timezone.utc).isoformat()

        if decision == "BUY":
            buy_power = self.cash * lev
            target_notional = min(self.equity * max_frac, buy_power * 0.999)
            if target_notional <= 0:
                return
            exec_px = price * (1.0 + tc_slip)
            fee = self._costs(config, target_notional)
            qty = target_notional / exec_px
            cost = qty * exec_px + fee
            if cost > self.cash + 1e-6:
                qty = (self.cash - fee) / exec_px if exec_px > 0 else 0.0
                cost = qty * exec_px + fee
            if qty <= 0:
                return
            old_q = float(pos["quantity"])
            old_avg = pos.get("avg_entry_price")
            new_q = old_q + qty
            if new_q > 0:
                if old_q > 0 and old_avg is not None:
                    pos["avg_entry_price"] = (old_q * float(old_avg) + qty * exec_px) / new_q
                else:
                    pos["avg_entry_price"] = exec_px
            pos["quantity"] = new_q
            self.cash -= cost
            self.fees_paid += fee
            self.historical_trades.append(
                TradeRecord(
                    trade_id=self._next_trade_id(),
                    symbol=symbol,
                    side="BUY",
                    quantity=qty,
                    price=exec_px,
                    fees=fee,
                )
            )
            _touch_position()

        elif decision == "SELL":
            old_q = float(pos["quantity"])
            if old_q <= 0 and not config.advanced.short_selling_allowed:
                return
            exec_px = price * (1.0 - tc_slip)
            qty = abs(old_q) if old_q > 0 else min(self.equity * max_frac / price, self.cash / price)
            if old_q > 0:
                qty = old_q
            fee = self._costs(config, qty * exec_px)
            proceeds = qty * exec_px - fee
            if old_q > 0:
                avg = float(pos["avg_entry_price"] or exec_px)
                self.realized_pnl += qty * (exec_px - avg)
                pos["quantity"] = 0.0
                pos["avg_entry_price"] = None
            self.cash += proceeds
            self.fees_paid += fee
            self.historical_trades.append(
                TradeRecord(
                    trade_id=self._next_trade_id(),
                    symbol=symbol,
                    side="SELL",
                    quantity=qty,
                    price=exec_px,
                    fees=fee,
                )
            )
            _touch_position()

        self.peak_equity = max(self.peak_equity, self.equity)

    def to_status(self, config: PortfolioConfigRoot, prices: dict[str, float]) -> PortfolioStatus:
        self.mark_to_market(prices)
        positions_out: dict[str, PositionSnapshot] = {}
        u_pnl = self.unrealized_pnl(prices)
        for sym, pos in self.positions.items():
            qty = float(pos["quantity"])
            if qty == 0:
                continue
            px = float(prices.get(sym, pos.get("mark_price") or 0.0))
            avg = pos.get("avg_entry_price")
            mv = qty * px
            up = qty * (px - float(avg)) if avg is not None else 0.0
            positions_out[sym] = PositionSnapshot(
                symbol=sym,
                quantity=qty,
                avg_entry_price=float(avg) if avg is not None else None,
                market_value=mv,
                unrealized_pnl=up,
                updated_at=pos.get("updated_at"),
            )
        return PortfolioStatus(
            portfolio_id=self.portfolio_id,
            portfolio_name=self.portfolio_name,
            cash=self.cash,
            equity=self.equity,
            peak_equity=self.peak_equity,
            unrealized_pnl=u_pnl,
            realized_pnl=self.realized_pnl,
            fees_paid=self.fees_paid,
            drawdown=self.drawdown(),
            positions=positions_out,
            active_trades=list(self.active_trades),
            historical_trades=list(self.historical_trades)[-200:],
            agent_decisions=list(self.agent_decisions)[-200:],
        )
