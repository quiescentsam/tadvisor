"""In-process registry for API/CLI: config + ledger + isolated memory per portfolio."""

from __future__ import annotations

from threading import Lock

from memory.store import InMemoryStore
from orchestrator.trading_orchestrator import TradingOrchestrator
from schemas.portfolio_config import PortfolioConfigRoot
from schemas.portfolio_status import PortfolioStatus

from ledger.csv_store import save_ledger_if_enabled, try_load_ledger
from portfolio.ledger import PortfolioLedger
from portfolio.simulator import SimulationResult, run_single_pass_simulation


class PortfolioRuntimeRegistry:
    """Thread-safe map of portfolio_id → runtime state."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._entries: dict[str, dict[str, object]] = {}

    def register(self, config: PortfolioConfigRoot) -> str:
        pid = config.resolved_portfolio_id()
        with self._lock:
            ledger = try_load_ledger(config)
            if ledger is None:
                ledger = PortfolioLedger.from_config(config)
                save_ledger_if_enabled(ledger)
            self._entries[pid] = {
                "config": config,
                "ledger": ledger,
                "memory": InMemoryStore(),
            }
        return pid

    def get(self, portfolio_id: str) -> dict[str, object]:
        with self._lock:
            ent = self._entries.get(portfolio_id)
            if ent is None:
                raise KeyError(portfolio_id)
            return ent

    def list_ids(self) -> list[str]:
        with self._lock:
            return sorted(self._entries.keys())

    def reset_ledger(self, portfolio_id: str) -> None:
        with self._lock:
            ent = self._entries.get(portfolio_id)
            if ent is None:
                raise KeyError(portfolio_id)
            cfg = ent["config"]
            assert isinstance(cfg, PortfolioConfigRoot)
            ent["ledger"] = PortfolioLedger.from_config(cfg)
            save_ledger_if_enabled(ent["ledger"])

    def run_simulation(
        self,
        portfolio_id: str,
        prices: dict[str, float],
        *,
        reset: bool = False,
    ) -> SimulationResult:
        with self._lock:
            ent = self._entries.get(portfolio_id)
            if ent is None:
                raise KeyError(portfolio_id)
            config = ent["config"]
            memory = ent["memory"]
            assert isinstance(config, PortfolioConfigRoot)
            assert isinstance(memory, InMemoryStore)
            if reset:
                ent["ledger"] = PortfolioLedger.from_config(config)
                save_ledger_if_enabled(ent["ledger"])
            ledger = ent["ledger"]
            assert isinstance(ledger, PortfolioLedger)

        orch = TradingOrchestrator(memory=memory, portfolio_id=portfolio_id)
        result = run_single_pass_simulation(config, orch, prices, ledger=ledger)
        save_ledger_if_enabled(ledger)
        return result

    def status(self, portfolio_id: str, prices: dict[str, float]) -> PortfolioStatus:
        ent = self.get(portfolio_id)
        config = ent["config"]
        ledger = ent["ledger"]
        assert isinstance(config, PortfolioConfigRoot)
        assert isinstance(ledger, PortfolioLedger)
        return ledger.to_status(config, prices)

    def memory_snapshot(self, portfolio_id: str) -> dict[str, object]:
        ent = self.get(portfolio_id)
        mem = ent["memory"]
        assert isinstance(mem, InMemoryStore)
        return mem.snapshot()
