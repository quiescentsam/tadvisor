# Portfolio module

Runtime pieces for **YAML-validated portfolio policies**, **ledger / status**, and **single-pass simulation** alongside the existing multi-agent orchestrator.

## Layout

| Path | Role |
|------|------|
| `loader.py` | `yaml.safe_load` → `PortfolioConfigRoot` |
| `ledger.py` | Cash, positions, fills, agent decision log → `PortfolioStatus` |
| `mapper.py` | `PortfolioConfigRoot` + ledger → agent `PortfolioState` |
| `simulator.py` | One loop over `list_of_assets` with `TradingOrchestrator.run_with_trace` |
| `metrics.py` | Drawdown, return, Sharpe, comparison ranking |
| `registry.py` | Per-`portfolio_id` config + ledger + isolated `InMemoryStore` |
| `runtime.py` | Process-wide `default_registry` (shared by CLI + API in one process) |

## Orchestrator integration

- `TradingOrchestrator.run_with_trace` returns `OrchestratorTrace` (research, risk, final).  
- Optional `portfolio_id` tags memory rows for isolation when using a shared pattern; **tests and registry use a dedicated `InMemoryStore` per portfolio** to avoid cross-talk.

## Ledger semantics

The ledger is **educational**: BUY sizes from equity × sizing fraction (capped by cash × leverage), fills at price ± slippage bps, and subtracts commission+slippage fees on notional. SELL flattens long exposure when `short_selling_allowed` is false.

## Parallel runs

Use `tadvisor-portfolio run-parallel --glob 'configs/portfolios/*.yaml'` (async gather + thread pool) or `asyncio.gather` in your own harness with **separate** `InMemoryStore` + `TradingOrchestrator` per portfolio.
