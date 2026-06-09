# TAdvisor — Multi-agent trading scaffold (LangChain)

Production-oriented Python layout for three cooperating agents:

1. **Coordinator** — validates `PortfolioState`, plans which agents run, normalizes symbol.
2. **Market Researcher** — pulls mock OHLCV + sentiment, emits `MarketResearchOutput`.
3. **Risk Advisor** — combines portfolio state + mock risk metrics, emits `RiskAssessmentOutput`.
4. **Senior Trader** — consumes structured JSON from both, emits `FinalTradingDecision`.

Inter-agent payloads are **Pydantic models** serialized to JSON inside prompts when the real LLM path is enabled (`MOCK_LLM=false`).

## Documentation

| Guide | Description |
| --- | --- |
| [docs/glossary.md](docs/glossary.md) | Financial terms used in this repo (e.g. [equity](docs/glossary.md#equity)). |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | Install, CLI, FastAPI, portfolios, and tests (primary walkthrough). |
| [cli/README.md](cli/README.md) | `tadvisor` / `tadvisor-portfolio` commands and workflows. |
| `api/` | FastAPI app (`uvicorn api:app`). |
| [portfolio/portfolios/README.md](portfolio/portfolios/README.md) | YAML portfolio layout, validation, and samples. |
| [portfolio/README.md](portfolio/README.md) | Loader, ledger, simulator, and package integration. |
| [tests/README.md](tests/README.md) | Pytest layout and how to run tests. |
| [portfolio/ledger-ui/README.md](portfolio/ledger-ui/README.md) | Next.js ledger UI (`cd portfolio/ledger-ui && npm run dev`). |

## Portfolio configs, ledger, and testing

- **YAML portfolios:** one file per strategy under `portfolio/portfolios/` (see [portfolio/portfolios/README.md](portfolio/portfolios/README.md) and the commented [portfolio/portfolios/sample_annotated.yaml](portfolio/portfolios/sample_annotated.yaml)). Validated by `schemas/portfolio/config.py` (`PortfolioConfigRoot`), loaded via `portfolio.loader`.
- **Status tracking:** `portfolio/book.py` (`PortfolioLedger`) + `schemas/portfolio/status.py` expose cash, positions, PnL, drawdown, trades, and per-step agent payloads (`AgentDecisionRecord`). CSV persistence lives in `portfolio/ledger/`; default data dir is `portfolio/ledger_data/` (override with `LEDGER_DIR`).
- **Simulation:** `portfolio/simulator.py` runs a **single pass** over `list_of_assets` (mark → `run_with_trace` → apply decision). For parallel YAML runs, use the CLI or your own `asyncio.gather` with **separate** `InMemoryStore` per portfolio.
- **CLI:** `tadvisor` / `tadvisor-portfolio` (same entrypoint) — `decide` plus portfolio subcommands; see [cli/README.md](cli/README.md).
- **Tests:** `pytest` + [tests/README.md](tests/README.md).
- **Module docs:** [portfolio/README.md](portfolio/README.md).

## Project layout

```
tadvisor/
├── agents/
│   ├── decide.py               # public decide / adecide API
│   ├── llm_factory.py
│   ├── coordinator.py
│   ├── trading_graph.py          # LangGraph compile + routing
│   ├── trading_orchestrator.py
│   ├── market_researcher.py
│   ├── memory/                 # agent run traces (in-process / optional Redis)
│   │   └── store.py
│   ├── risk_advisor.py
│   └── senior_trader.py
├── api/
│   ├── __init__.py             # exports app for uvicorn api:app
│   ├── main.py                 # FastAPI app + router wiring
│   ├── decide.py               # /health, /decide
│   ├── memory.py               # /memory/snapshot
│   ├── portfolio.py            # /portfolios/*
│   ├── schemas.py              # request bodies
│   └── utils.py                # shared helpers
├── cli/
│   ├── __init__.py
│   ├── main.py                 # argparse entry + subcommand registration
│   ├── decide.py               # ``decide`` subcommand
│   ├── portfolio.py            # load, simulate, status, compare, run-parallel
│   ├── workflow.py             # trade-run (no HTTP twin)
│   ├── dev.py                  # pytest helper
│   ├── utils.py
│   └── README.md
├── portfolio/
│   ├── portfolios/             # YAML strategy configs (see README in folder)
│   ├── book.py                 # PortfolioLedger (executable book)
│   ├── backtest.py             # CLI mock backtest scaffold (`python -m portfolio.backtest`)
│   ├── ledger/                 # CSV persistence package
│   ├── ledger-ui/              # Next.js ledger frontend
│   ├── workflow/               # scheduler, trade_run, mock execution (hourly cycle)
│   ├── loader.py, mapper.py, simulator.py, metrics.py
│   ├── registry.py, runtime.py
│   └── README.md
├── config/
│   ├── settings.py
│   └── llm/                    # Ollama env (copy ollama.env.example → ollama.env)
├── docs/
│   ├── glossary.md
│   └── USER_GUIDE.md
├── schemas/
│   ├── agent/                  # agent I/O (`outputs.py`: PortfolioState, traces, decisions)
│   ├── portfolio/              # YAML config + status models (`config.py`, `status.py`)
│   └── workflow/               # trade-cycle runtime models (`runtime.py`)
├── tools/
├── tests/
│   ├── conftest.py
│   ├── test_smoke.py
│   ├── test_portfolio_config.py, test_ledger.py, test_simulator.py
│   └── README.md
├── pyproject.toml
├── requirements.txt
├── .env.example
└── README.md
```

## Setup

```bash
cd tadvisor
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env
```

**Using uv:** `uv sync` installs from **`pyproject.toml`** and **`uv.lock`** only. It does **not** read `requirements.txt`. Runtime dependencies are declared in `pyproject.toml`; `requirements.txt` is a convenience mirror for plain `pip` workflows. After dependency changes, refresh the lock and install:

```bash
uv lock
uv sync --extra dev
```

`--extra dev` adds `pytest` (see `[project.optional-dependencies]` in `pyproject.toml`).

- **Mock mode (default):** keep `MOCK_LLM=true` in `.env` — no API keys, deterministic heuristics.
- **Live LLM:** set `MOCK_LLM=false`, provide `OPENAI_API_KEY`, and optionally adjust `OPENAI_MODEL`. Each agent uses `ChatOpenAI.with_structured_output(...)` with explicit system prompts and JSON tool/research context.

Optional Redis memory: set `REDIS_URL=redis://localhost:6379/0` (falls back to in-memory if unreachable).

## Run examples

**Single decision (CLI)** (after `pip install -e .`):

```bash
MOCK_LLM=true tadvisor decide --symbol AAPL --equity 1000000
```

`--equity` is [account equity](docs/glossary.md#equity) for sizing and reporting in the agent request.

**Mock backtest loop** (legacy flat book, or YAML-driven symbols + `PortfolioState` from ledger):

```bash
MOCK_LLM=true python -m portfolio.backtest --symbols AAPL,MSFT,NVDA
MOCK_LLM=true python -m portfolio.backtest --portfolio-yaml portfolio/portfolios/conservative.yaml
```

**Portfolio CLI** (load, simulate, status, compare, pytest):

```bash
MOCK_LLM=true tadvisor-portfolio load --file portfolio/portfolios/conservative.yaml
MOCK_LLM=true tadvisor-portfolio simulate --id conservative_balanced --prices AAPL:190,MSFT:410
```

**FastAPI:**

```bash
MOCK_LLM=true uvicorn api:app --host 0.0.0.0 --port 8000
# POST /decide — JSON body matching PortfolioRequest
# POST /decide/stream — same body, NDJSON (one DecideStreamEvent per line)
# POST /portfolios/load — {"yaml_path": "/abs/path/to/portfolio.yaml"}
# POST /portfolios/{id}/simulate — {"prices": {"AAPL": 190}, "reset": false}
# POST /portfolios/{id}/status — {"prices": {...}}
# POST /portfolios/compare — {"portfolio_ids": ["a","b"], "metric": "max_drawdown"}
```

**Tests:**

```bash
MOCK_LLM=true python -m pytest tests/ -q
# or: MOCK_LLM=true tadvisor-portfolio pytest
```

## Final response shape

The agent pipeline returns `FinalTradingDecision`:

```json
{
  "decision": "BUY | SELL | HOLD",
  "confidence": 0.0,
  "reasoning": "string",
  "risk_summary": "string",
  "market_summary": "string"
}
```

`run_with_trace` additionally returns structured `MarketResearchOutput` and `RiskAssessmentOutput` for logging and `PortfolioStatus.agent_decisions`.

## Design notes

- **LangChain / LCEL:** each agent is a `Runnable` (typically `ChatPromptTemplate | llm.with_structured_output(Schema)`). The Market Researcher stage **invokes LangChain `@tool` functions** for mock data before structured synthesis.
- **Retries:** `tenacity` wraps transient model failures in `agents/llm_factory.py` (`invoke_with_retry` / `ainvoke_with_retry`).
- **Async:** `TradingOrchestrator.arun` / `arun_with_trace` and FastAPI `POST /decide` use `agents.decide.adecide` (async agent chain).
- **Extensibility:** swap tools for real brokers/data, plug a checkpointer (e.g. LangGraph) around the researcher, or add execution callbacks via `TradingOrchestrator.record_trade`.

## Disclaimer

This repository is **educational scaffolding** with synthetic data. It is not investment advice and is not production-ready for live trading without hardening, compliance review, and real execution/risk controls.
