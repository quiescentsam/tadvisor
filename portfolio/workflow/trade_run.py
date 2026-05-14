"""One trade cycle (hourly or manual): agents → constraints → mock execution → persistence."""

from __future__ import annotations

import asyncio
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import partial

from agents.trading_orchestrator import TradingOrchestrator
from schemas.agent.outputs import OrchestratorTrace, PortfolioState
from schemas.workflow.runtime import ExecutionResult, TradeCycleSummary

from portfolio.mapper import config_to_portfolio_state

from portfolio.ledger import append_positions_history_if_enabled, save_ledger_if_enabled
from portfolio.workflow.constraints import validate_and_resolve_decision
from portfolio.workflow.execution_engine import MockExecutionEngine
from portfolio.workflow.market_data import MarketDataProvider, MockMarketDataProvider
from portfolio.workflow.registry import TradingWorkflowRegistry, WorkflowPortfolioEntry
from portfolio.workflow.retry import async_retry

logger = logging.getLogger(__name__)


async def _run_agents(orch: TradingOrchestrator, pf: PortfolioState) -> OrchestratorTrace:
    return await orch.arun_with_trace(pf)


@dataclass
class TradeRunSettings:
    """Global defaults when portfolio YAML omits `execution_schedule`."""

    default_interval_seconds: int = 3600
    agent_retry_attempts: int = 3
    market_retry_attempts: int = 3


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def compute_scheduled_run_window_id(portfolio_id: str, now: datetime, interval_seconds: int) -> str:
    ts = int(now.timestamp())
    window_start = (ts // interval_seconds) * interval_seconds
    return f"sched:{portfolio_id}:{window_start}"


def resolve_interval_seconds(entry: WorkflowPortfolioEntry, settings: TradeRunSettings) -> int:
    sch = entry.config.execution_schedule
    if sch is not None:
        return sch.interval_seconds
    return settings.default_interval_seconds


def resolve_dry_run(entry: WorkflowPortfolioEntry, override: bool | None) -> bool:
    if override is not None:
        return override
    sch = entry.config.execution_schedule
    if sch is not None:
        return sch.dry_run
    return False


async def run_trade_cycle(
    registry: TradingWorkflowRegistry,
    portfolio_id: str,
    *,
    market: MarketDataProvider | None = None,
    settings: TradeRunSettings | None = None,
    manual: bool = False,
    dry_run_override: bool | None = None,
) -> TradeCycleSummary:
    """
    Execute one full evaluation pass over `list_of_assets` (sequential per symbol on one ledger).

    - Scheduled runs use idempotent `run_window_id` per interval bucket (checked under per-portfolio lock).
    - Manual runs skip idempotency and use a unique `manual:...` window id.
    """
    settings = settings or TradeRunSettings()
    market = market or MockMarketDataProvider()
    started = _utc_now().isoformat()
    correlation_id = str(uuid.uuid4())

    entry = await registry.get(portfolio_id)
    cfg = entry.config
    ledger = entry.ledger
    dry_run = resolve_dry_run(entry, dry_run_override)
    interval = resolve_interval_seconds(entry, settings)

    if manual:
        run_window_id = f"manual:{portfolio_id}:{uuid.uuid4().hex[:12]}"
    else:
        run_window_id = compute_scheduled_run_window_id(portfolio_id, _utc_now(), interval)

    orch = TradingOrchestrator(memory=entry.memory, portfolio_id=portfolio_id)
    executions: list[ExecutionResult] = []
    errors: list[str] = []

    async with entry.lock:
        if not manual and entry.has_completed_window(run_window_id):
            logger.info("Skipping idempotent window %s for %s", run_window_id, portfolio_id)
            return TradeCycleSummary(
                portfolio_id=portfolio_id,
                portfolio_name=cfg.portfolio_name,
                correlation_id=correlation_id,
                run_window_id=run_window_id,
                dry_run=dry_run,
                started_at=started,
                completed_at=_utc_now().isoformat(),
                skipped_idempotent=True,
            )

        try:
            prices = await async_retry(
                lambda: market.get_last_prices(cfg.list_of_assets),
                attempts=settings.market_retry_attempts,
                name=f"market_data:{portfolio_id}",
            )
        except Exception as exc:
            logger.exception("Market data failed for %s", portfolio_id)
            return TradeCycleSummary(
                portfolio_id=portfolio_id,
                portfolio_name=cfg.portfolio_name,
                correlation_id=correlation_id,
                run_window_id=run_window_id,
                dry_run=dry_run,
                started_at=started,
                errors=[f"market_data: {exc}"],
            )

        engine = MockExecutionEngine(ledger, cfg)

        for step_i, symbol in enumerate(cfg.list_of_assets):
            ledger.mark_to_market(prices)
            try:
                pf = config_to_portfolio_state(cfg, ledger, symbol)

                trace = await async_retry(
                    partial(_run_agents, orch, pf),
                    attempts=settings.agent_retry_attempts,
                    name=f"agents:{portfolio_id}:{symbol}",
                )
                effective, violations = validate_and_resolve_decision(
                    config=cfg,
                    ledger=ledger,
                    symbol=symbol,
                    trace=trace,
                )
                ex = engine.execute(
                    symbol=symbol,
                    requested=trace.final.decision,
                    effective=effective,
                    price=float(prices.get(symbol, 100.0)),
                    step=step_i,
                    correlation_id=correlation_id,
                    run_window_id=run_window_id,
                    dry_run=dry_run,
                    trace=trace,
                )
                ex.constraint_violations.extend(violations)
                executions.append(ex)
                if ex.trade is not None:
                    orch.record_trade(ex.trade.model_dump(mode="json"))
            except Exception as exc:
                msg = f"{symbol}: {exc}"
                logger.exception("Step failed for %s", portfolio_id)
                errors.append(msg)

        ledger.mark_to_market(prices)
        cycle_ts = _utc_now().isoformat()
        entry.last_execution_ts = cycle_ts
        entry.last_correlation_id = correlation_id
        ledger.stamp_positions_after_cycle(list(cfg.list_of_assets), prices, cycle_ts_iso=cycle_ts)
        if not manual:
            entry.mark_window_completed(run_window_id)

        trades_executed = sum(1 for e in executions if e.trade is not None)
        summary = TradeCycleSummary(
            portfolio_id=portfolio_id,
            portfolio_name=cfg.portfolio_name,
            correlation_id=correlation_id,
            run_window_id=run_window_id,
            dry_run=dry_run,
            started_at=started,
            completed_at=_utc_now().isoformat(),
            symbols_evaluated=len(cfg.list_of_assets),
            trades_executed=trades_executed,
            executions=executions,
            errors=errors,
        )
        entry.last_summary = summary
        append_positions_history_if_enabled(
            ledger,
            symbols=list(cfg.list_of_assets),
            prices=prices,
            cycle_ts=cycle_ts,
            correlation_id=correlation_id,
            run_window_id=run_window_id,
        )
        save_ledger_if_enabled(ledger)

    logger.info(
        "trade_run complete portfolio=%s correlation=%s trades=%s dry_run=%s errors=%s",
        portfolio_id,
        correlation_id,
        trades_executed,
        dry_run,
        len(errors),
    )
    return summary


async def run_trade_cycle_safe(
    registry: TradingWorkflowRegistry,
    portfolio_id: str,
    **kwargs: object,
) -> TradeCycleSummary:
    """Never raises; surfaces failure on `TradeCycleSummary.errors`."""
    try:
        return await run_trade_cycle(registry, portfolio_id, **kwargs)  # type: ignore[arg-type]
    except Exception as exc:
        logger.exception("Fatal trade_run for %s", portfolio_id)
        return TradeCycleSummary(
            portfolio_id=portfolio_id,
            portfolio_name=portfolio_id,
            correlation_id=str(uuid.uuid4()),
            run_window_id="error",
            dry_run=False,
            started_at=_utc_now().isoformat(),
            errors=[f"fatal: {exc}"],
        )


async def run_all_portfolios_parallel(
    registry: TradingWorkflowRegistry,
    *,
    market: MarketDataProvider | None = None,
    settings: TradeRunSettings | None = None,
    manual: bool = False,
    dry_run_override: bool | None = None,
) -> list[TradeCycleSummary]:
    """Run each registered portfolio concurrently (isolated ledgers)."""
    ids = registry.list_ids()
    tasks = [
        run_trade_cycle_safe(
            registry,
            pid,
            market=market,
            settings=settings,
            manual=manual,
            dry_run_override=dry_run_override,
        )
        for pid in ids
    ]
    return list(await asyncio.gather(*tasks))
