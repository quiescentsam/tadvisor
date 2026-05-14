# Production-Grade Hourly Trading Workflow

This document describes the **scheduler + multi-agent decision + mock execution + portfolio state** system implemented under `portfolio/workflow/`. It is mock-data only, async-first, and structured so real brokers, databases, and distributed workers can replace individual components.

---

## 1. Architecture

```mermaid
flowchart TB
  subgraph schedule [Scheduling]
    APS[APScheduler AsyncIOScheduler]
    Manual[CLI / API manual trigger]
  end

  subgraph core [Per portfolio isolated]
    TR[trade_run.run_trade_cycle]
    MD[MockMarketDataProvider]
    OR[TradingOrchestrator arun_with_trace]
    CV[constraints.validate_and_resolve_decision]
    EX[MockExecutionEngine]
    LD[PortfolioLedger]
    MEM[InMemoryStore per portfolio]
  end

  subgraph obs [Observability]
    LOG[Structured logging + correlation_id]
    ST[status.get_* APIs]
  end

  APS --> TR
  Manual --> TR
  TR --> MD
  TR --> OR
  OR --> CV
  CV --> EX
  EX --> LD
  OR --> MEM
  TR --> LOG
  LD --> ST
```

| Layer | Responsibility |
|--------|----------------|
| **`portfolio/workflow/scheduler_service.py`** | APScheduler interval job calling `run_all_portfolios_parallel` (`manual=False`, idempotent windows). |
| **`portfolio/workflow/trade_run.py`** | One cycle: prices → per-symbol agents (async + retry) → constraints → execution → summary. **Manual** runs use `manual=True` (separate code path / semantics). |
| **`agents/trading_orchestrator.py`** | Multi-agent chain; persists agent/decision blobs to `MemoryStore`. |
| **`portfolio/workflow/constraints.py`** | Policy gates: drawdown, `safe_to_trade`, max positions, shorting. |
| **`portfolio/workflow/execution_engine.py`** | Mock fills via existing `PortfolioLedger.apply_decision` (slippage + commission already in ledger). |
| **`portfolio/workflow/registry.py`** | One `WorkflowPortfolioEntry` per `portfolio_id`: own ledger, memory, `asyncio.Lock`, idempotency window set. |
| **`portfolio/workflow/status.py`** | `get_portfolio_status`, `get_last_run_summary`, `get_trade_history`. |

---

## 2. Hourly cycle sequence

```mermaid
sequenceDiagram
  participant S as Scheduler
  participant TR as trade_run
  participant M as MockMarketDataProvider
  participant O as TradingOrchestrator
  participant C as constraints
  participant E as MockExecutionEngine
  participant L as PortfolioLedger

  S->>TR: run_trade_cycle (scheduled)
  TR->>TR: acquire portfolio lock, idempotency key
  TR->>M: get_last_prices (retry/backoff)
  loop each symbol in list_of_assets
    TR->>L: mark_to_market
    TR->>O: arun_with_trace (retry)
    TR->>C: validate_and_resolve_decision
    TR->>E: execute (dry_run optional)
    E->>L: record_trace + apply_decision
  end
  TR->>TR: last_summary, mark window completed
```

---

## 3. Pydantic models (`schemas/workflow/runtime.py`)

| Model | Role |
|--------|------|
| **`OpenOrder`** | Placeholder for working orders (mock lists usually empty). |
| **`PortfolioBookState`** | Full book: cash, equity, positions, PnL, open orders, trade tail, `last_execution_ts`, `correlation_id`. |
| **`Trade`** | Auditable fill with `correlation_id` + `run_window_id`. |
| **`ExecutionResult`** | Per-symbol outcome: requested vs effective decision, fees/slippage metadata, optional `Trade`, `constraint_violations`. |
| **`TradeCycleSummary`** | One run: counts, `executions[]`, `errors[]`, `skipped_idempotent`. |

Agent-facing **`PortfolioState`** remains in `schemas/agent/outputs.py` (single-symbol view for LLM tools).

---

## 4. Scheduler approach

- **Library:** APScheduler 3.x `AsyncIOScheduler` + `IntervalTrigger(seconds=…)`.
- **Defaults:** `TradeRunSettings.default_interval_seconds` (3600). Per-portfolio override via YAML `execution_schedule.interval_seconds` (used for **idempotency window length**, not APScheduler multi-interval per portfolio in the reference `TradingSchedulerService` — extend by registering one job per portfolio if needed).
- **Manual:** `run_trade_cycle(..., manual=True)` or `TradingSchedulerService.trigger_portfolio_now` — **no** shared idempotency bucket; each run gets `manual:{portfolio_id}:{uuid}`.
- **Parallel portfolios:** `asyncio.gather` in `run_all_portfolios_parallel` — separate ledgers, no shared mutable state.
- **Idempotency:** Under each portfolio’s `asyncio.Lock`, skip if `sched:{portfolio_id}:{window_start_unix}` already in `_completed_run_windows`.

---

## 5. Example YAML (`execution_schedule`)

Optional block on any validated portfolio file:

```yaml
execution_schedule:
  interval_seconds: 3600
  dry_run: false
  jitter_seconds: 0
  enabled: true
```

Multi-portfolio manifest (operational convention — load in your runner):

See `portfolio/workflow/examples/example_schedule.yaml`.

---

## 6. Example execution trace (one cycle, abbreviated)

After `tadvisor-portfolio trade-run --file portfolio/portfolios/conservative.yaml --dry-run`:

```json
{
  "portfolio_id": "conservative_balanced",
  "portfolio_name": "Conservative Balanced",
  "correlation_id": "a1b2c3d4-...",
  "run_window_id": "manual:conservative_balanced:9f3e2a1b0c4d",
  "dry_run": true,
  "started_at": "2026-05-13T12:00:00.123456+00:00",
  "completed_at": "2026-05-13T12:00:04.567890+00:00",
  "symbols_evaluated": 7,
  "trades_executed": 0,
  "executions": [
    {
      "symbol": "NVDA",
      "requested_decision": "BUY",
      "effective_decision": "BUY",
      "success": true,
      "dry_run": true,
      "message": "dry_run: ledger not mutated"
    }
  ],
  "errors": [],
  "skipped_idempotent": false
}
```

---

## 7. Folder structure

```
portfolio/workflow/
  __init__.py           # Public exports
  registry.py           # Per-portfolio isolation + locks + idempotency
  trade_run.py          # Core cycle (manual vs scheduled)
  scheduler_service.py  # APScheduler wiring
  market_data.py        # MockMarketDataProvider (protocol: MarketDataProvider)
  constraints.py        # Pre-trade validation
  execution_engine.py   # MockExecutionEngine → ledger
  retry.py              # Async exponential backoff
  status.py             # get_portfolio_status, get_last_run_summary, get_trade_history
schemas/
  agent/outputs.py      # Agent I/O, PortfolioState, OrchestratorTrace
  portfolio/config.py   # PortfolioConfigRoot (YAML)
  portfolio/status.py   # PortfolioStatus, TradeRecord, …
  workflow/runtime.py   # Book state, Trade, ExecutionResult, TradeCycleSummary
docs/
  trading_workflow_design.md
portfolio/workflow/examples/
  example_schedule.yaml
```

---

## 8. Failure handling & bonus features

| Feature | Implementation |
|---------|----------------|
| **Backoff retry** | `portfolio/workflow/retry.async_retry` on market data and agent invocation. |
| **Parallel async** | `run_all_portfolios_parallel` uses `asyncio.gather`. |
| **Config schedule** | `execution_schedule` on `PortfolioConfigRoot`. |
| **Dry-run** | `dry_run` in YAML or `dry_run_override=True` on `run_trade_cycle`; `MockExecutionEngine` skips ledger writes. |
| **Per-portfolio errors** | Symbol-level `try/except` → `TradeCycleSummary.errors`; other portfolios continue. |

---

## 9. CLI

```bash
tadvisor-portfolio trade-run --file portfolio/portfolios/conservative.yaml
tadvisor-portfolio trade-run --file portfolio/portfolios/conservative.yaml --dry-run --seed 42
```

Programmatic manual run (kept separate from scheduler):

```python
import asyncio
from portfolio.loader import load_portfolio_config
from portfolio.workflow.registry import TradingWorkflowRegistry
from portfolio.workflow.trade_run import run_trade_cycle

async def main():
    reg = TradingWorkflowRegistry()
    cfg = load_portfolio_config("portfolio/portfolios/conservative.yaml")
    reg.register_config(cfg)
    return await run_trade_cycle(reg, cfg.resolved_portfolio_id(), manual=True)

asyncio.run(main())
```

---

## 10. Production extensions

- Replace `MockMarketDataProvider` with a real `MarketDataProvider` implementation.
- Persist `_completed_run_windows` and `TradeCycleSummary` in Redis/Postgres for multi-worker idempotency.
- Swap `AsyncIOScheduler` for Celery Beat + Redis broker if horizontal scale is required.
- Attach OpenTelemetry traces: reuse `correlation_id` as trace id.
