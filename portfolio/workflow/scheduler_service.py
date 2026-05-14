"""APScheduler-based hourly jobs + optional manual trigger hook."""

from __future__ import annotations

import logging
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from portfolio.workflow.market_data import MarketDataProvider, MockMarketDataProvider
from portfolio.workflow.registry import TradingWorkflowRegistry, default_workflow_registry
from portfolio.workflow.trade_run import TradeRunSettings, run_all_portfolios_parallel, run_trade_cycle_safe

logger = logging.getLogger(__name__)


class TradingSchedulerService:
    """
    Configurable interval scheduler (default 1 hour).
    Manual runs stay in `portfolio.workflow.trade_run.run_trade_cycle` / CLI — not duplicated here.
    """

    def __init__(
        self,
        registry: TradingWorkflowRegistry | None = None,
        *,
        settings: TradeRunSettings | None = None,
        market: MarketDataProvider | None = None,
    ) -> None:
        self._registry = registry or default_workflow_registry
        self._settings = settings or TradeRunSettings()
        self._market = market or MockMarketDataProvider()
        self._scheduler: AsyncIOScheduler | None = None

    async def _tick_all_async(self) -> None:
        await run_all_portfolios_parallel(
            self._registry,
            market=self._market,
            settings=self._settings,
            manual=False,
        )

    def start(self, *, interval_seconds: int | None = None) -> None:
        interval = interval_seconds or self._settings.default_interval_seconds
        if self._scheduler is not None:
            logger.warning("Scheduler already started")
            return
        self._scheduler = AsyncIOScheduler()
        self._scheduler.add_job(
            self._tick_all_async,
            IntervalTrigger(seconds=interval),
            id="tadvisor_all_portfolios",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.start()
        logger.info("TradingSchedulerService started interval_seconds=%s", interval)

    def shutdown(self, *, wait: bool = True) -> None:
        if self._scheduler is not None:
            self._scheduler.shutdown(wait=wait)
            self._scheduler = None
            logger.info("TradingSchedulerService stopped")

    async def trigger_portfolio_now(self, portfolio_id: str) -> Any:
        """On-demand single-portfolio cycle (manual semantics, no idempotency window)."""
        return await run_trade_cycle_safe(
            self._registry,
            portfolio_id,
            market=self._market,
            settings=self._settings,
            manual=True,
        )
