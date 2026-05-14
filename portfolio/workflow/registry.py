"""Isolated per-portfolio runtime: config, ledger, memory, last cycle summary."""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass, field

from agents.memory.store import InMemoryStore, MemoryStore
from schemas.portfolio.config import PortfolioConfigRoot
from schemas.workflow.runtime import TradeCycleSummary

from portfolio.book import PortfolioLedger
from portfolio.ledger import save_ledger_if_enabled, try_load_ledger


@dataclass
class WorkflowPortfolioEntry:
    """One portfolio's book + policy; never share ledgers across entries."""

    config: PortfolioConfigRoot
    ledger: PortfolioLedger
    memory: MemoryStore = field(default_factory=InMemoryStore)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    last_summary: TradeCycleSummary | None = None
    last_correlation_id: str | None = None
    last_execution_ts: str | None = None
    _completed_run_windows: set[str] = field(default_factory=set)

    def has_completed_window(self, run_window_id: str) -> bool:
        return run_window_id in self._completed_run_windows

    def mark_window_completed(self, run_window_id: str) -> None:
        self._completed_run_windows.add(run_window_id)


class TradingWorkflowRegistry:
    """
    Register portfolios by id for scheduler + manual `trade_run`.
    Each entry has its own asyncio.Lock so concurrent cycles for the same portfolio serialize.
    """

    def __init__(self) -> None:
        self._entries: dict[str, WorkflowPortfolioEntry] = {}
        self._mut = threading.Lock()

    def register_config(self, config: PortfolioConfigRoot) -> str:
        pid = config.resolved_portfolio_id()
        with self._mut:
            if pid not in self._entries:
                ledger = try_load_ledger(config)
                if ledger is None:
                    ledger = PortfolioLedger.from_config(config)
                    save_ledger_if_enabled(ledger)
                self._entries[pid] = WorkflowPortfolioEntry(
                    config=config,
                    ledger=ledger,
                    memory=InMemoryStore(),
                )
            else:
                self._entries[pid].config = config
        return pid

    async def get(self, portfolio_id: str) -> WorkflowPortfolioEntry:
        ent = self._entries.get(portfolio_id)
        if ent is None:
            raise KeyError(portfolio_id)
        return ent

    def get_sync(self, portfolio_id: str) -> WorkflowPortfolioEntry:
        ent = self._entries.get(portfolio_id)
        if ent is None:
            raise KeyError(portfolio_id)
        return ent

    def list_ids(self) -> list[str]:
        with self._mut:
            return sorted(self._entries.keys())


default_workflow_registry = TradingWorkflowRegistry()
