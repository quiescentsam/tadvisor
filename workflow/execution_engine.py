"""Mock execution engine: delegates to ledger (slippage + fees already in ledger)."""

from __future__ import annotations

import logging
from typing import Literal

from schemas.agent_outputs import OrchestratorTrace
from schemas.portfolio_config import PortfolioConfigRoot
from schemas.runtime_trading import ExecutionResult, Trade

from portfolio.ledger import PortfolioLedger

logger = logging.getLogger(__name__)

Decision = Literal["BUY", "SELL", "HOLD"]


class MockExecutionEngine:
    """Simulates market orders via `PortfolioLedger.apply_decision`."""

    def __init__(self, ledger: PortfolioLedger, config: PortfolioConfigRoot) -> None:
        self._ledger = ledger
        self._config = config

    def execute(
        self,
        *,
        symbol: str,
        requested: Decision,
        effective: Decision,
        price: float,
        step: int,
        correlation_id: str,
        run_window_id: str,
        dry_run: bool,
        trace: OrchestratorTrace,
    ) -> ExecutionResult:
        tc = self._config.advanced.transaction_costs
        slip = float(tc.slippage_bps)
        comm = float(tc.commission_bps)

        if dry_run:
            return ExecutionResult(
                symbol=symbol,
                requested_decision=requested,
                effective_decision=effective,
                success=True,
                dry_run=True,
                correlation_id=correlation_id,
                run_window_id=run_window_id,
                message="dry_run: ledger not mutated",
                slippage_bps_applied=slip,
                commission_bps_applied=comm,
                trade=None,
            )

        trades_before = len(self._ledger.historical_trades)
        self._ledger.record_trace(step, symbol, trace)
        if effective == "HOLD" or price <= 0:
            return ExecutionResult(
                symbol=symbol,
                requested_decision=requested,
                effective_decision="HOLD",
                success=True,
                dry_run=False,
                correlation_id=correlation_id,
                run_window_id=run_window_id,
                message="no trade (trace recorded)",
                slippage_bps_applied=0.0,
                commission_bps_applied=0.0,
            )

        self._ledger.apply_decision(
            symbol=symbol,
            decision=effective,
            price=price,
            _step=step,
            config=self._config,
        )
        trades_after = len(self._ledger.historical_trades)
        trade_model: Trade | None = None
        if trades_after > trades_before:
            last = self._ledger.historical_trades[-1]
            trade_model = Trade(
                trade_id=last.trade_id,
                symbol=last.symbol,
                side=last.side,
                quantity=last.quantity,
                price=last.price,
                fees=last.fees,
                correlation_id=correlation_id,
                run_window_id=run_window_id,
                status="filled",
            )
            logger.info("Executed %s %s qty=%.4f px=%.4f", effective, symbol, last.quantity, last.price)
        else:
            logger.info("No fill for %s effective=%s (insufficient cash or flat)", symbol, effective)

        return ExecutionResult(
            symbol=symbol,
            requested_decision=requested,
            effective_decision=effective,
            success=True,
            dry_run=False,
            correlation_id=correlation_id,
            run_window_id=run_window_id,
            message="applied to ledger",
            slippage_bps_applied=slip,
            commission_bps_applied=comm,
            trade=trade_model,
        )
