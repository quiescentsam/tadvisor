# Portfolio module

Runtime pieces for **YAML-validated portfolio policies**, **ledger / status**, **single-pass simulation**, and a **simple sequential backtest** (`portfolio/backtest.py`), using the multi-agent stack in `agents/`.

Financial terms: [docs/glossary.md](../docs/glossary.md).

## Layout

| Path | Role |
|------|------|
| `workflow/` | Scheduled / manual trade cycles (`trade_run`, registry, mock execution) |
| `loader.py` | `yaml.safe_load` → `PortfolioConfigRoot` |
| `book.py` | Cash, positions, fills, agent decision log → `PortfolioLedger` → `PortfolioStatus` |
| `ledger/` | CSV persistence (`save_ledger`, `try_load_ledger`, …) for `PortfolioLedger` |
| `ledger_data/` | Default on-disk root for CSV snapshots (`LEDGER_DIR`; gitignored `*.csv`) |
| `ledger-ui/` | Next.js app to browse saved ledgers (same default dir as Python) |
| `mapper.py` | `PortfolioConfigRoot` + ledger → agent `PortfolioState` |
| `backtest.py` | CLI / `run_simple_backtest` — sequential symbols through `TradingOrchestrator.run` (scaffold vs `simulator.py`) |
| `simulator.py` | One loop over `list_of_assets` with `TradingOrchestrator.run_with_trace` |
| `metrics.py` | Drawdown, return, Sharpe, comparison ranking |
| `registry.py` | Per-`portfolio_id` config + ledger + isolated `InMemoryStore` |
| `runtime.py` | Process-wide `default_registry` (shared by CLI + API in one process) |

## Agent pipeline integration

- `TradingOrchestrator.run_with_trace` returns `OrchestratorTrace` (research, risk, final).  
- Optional `portfolio_id` tags memory rows for isolation when using a shared pattern; **tests and registry use a dedicated `InMemoryStore` per portfolio** to avoid cross-talk.

## Ledger semantics

The ledger is **educational**: BUY sizes from [equity](../docs/glossary.md#equity) × sizing fraction (capped by cash × leverage), fills at price ± slippage bps, and subtracts commission+slippage fees on notional. SELL flattens long exposure when `short_selling_allowed` is false.

## Parallel runs

Use `tadvisor-portfolio run-parallel --glob 'portfolio/portfolios/*.yaml'` (async gather + thread pool) or `asyncio.gather` in your own harness with **separate** `InMemoryStore` + `TradingOrchestrator` per portfolio.
