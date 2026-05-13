# TAdvisor — Multi-agent trading scaffold (LangChain)

Production-oriented Python layout for three cooperating agents:

1. **Market Researcher** — pulls mock OHLCV + sentiment, emits `MarketResearchOutput`.
2. **Risk Advisor** — combines portfolio state + mock risk metrics, emits `RiskAssessmentOutput`.
3. **Senior Trader** — consumes structured JSON from both, emits `FinalTradingDecision`.

Inter-agent payloads are **Pydantic models** serialized to JSON inside prompts when the real LLM path is enabled (`MOCK_LLM=false`).

## User guide

Step-by-step usage (install, CLI, API, portfolios, tests): **[docs/USER_GUIDE.md](docs/USER_GUIDE.md)**.

## Portfolio configs, ledger, and testing

- **YAML portfolios:** one file per strategy under `configs/portfolios/` (see [configs/portfolios/README.md](configs/portfolios/README.md) and the commented [configs/portfolios/sample_annotated.yaml](configs/portfolios/sample_annotated.yaml)). Validated by `schemas/portfolio_config.py`, loaded via `portfolio.loader`.
- **Status tracking:** `portfolio/ledger.py` + `schemas/portfolio_status.py` expose cash, positions, PnL, drawdown, trades, and per-step agent payloads (`AgentDecisionRecord`).
- **Simulation:** `portfolio/simulator.py` runs a **single pass** over `list_of_assets` (mark → `run_with_trace` → apply decision). For parallel YAML runs, use the CLI or your own `asyncio.gather` with **separate** `InMemoryStore` per portfolio.
- **CLI:** `tadvisor-portfolio` — [cli/README.md](cli/README.md).
- **Tests:** `pytest` + [tests/README.md](tests/README.md).
- **Module docs:** [portfolio/README.md](portfolio/README.md).

## Project layout

```
tadvisor/
├── agents/
│   ├── llm_factory.py
│   ├── market_researcher.py
│   ├── risk_advisor.py
│   └── senior_trader.py
├── cli/
│   ├── app.py                  # tadvisor-portfolio CLI
│   └── README.md
├── config/
│   └── settings.py
├── docs/
│   └── USER_GUIDE.md           # Consolidated user guide
├── configs/
│   └── portfolios/             # sample_annotated.yaml, examples, README
├── memory/
│   └── store.py
├── orchestrator/
│   ├── trading_orchestrator.py # Research → Risk → Senior (+ run_with_trace)
│   └── backtest.py             # Optional --portfolio-yaml
├── portfolio/
│   ├── loader.py, ledger.py, mapper.py, simulator.py, metrics.py
│   ├── registry.py, runtime.py
│   └── README.md
├── schemas/
│   ├── agent_outputs.py        # Agent I/O + OrchestratorTrace
│   ├── portfolio_config.py   # YAML root model
│   └── portfolio_status.py   # PortfolioStatus snapshots
├── tools/
├── tests/
│   ├── conftest.py
│   ├── test_smoke.py
│   ├── test_portfolio_config.py, test_ledger.py, test_simulator.py
│   └── README.md
├── api.py                      # FastAPI: /decide + portfolio routes
├── main.py                     # CLI single run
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

- **Mock mode (default):** keep `MOCK_LLM=true` in `.env` — no API keys, deterministic heuristics.
- **Live LLM:** set `MOCK_LLM=false`, provide `OPENAI_API_KEY`, and optionally adjust `OPENAI_MODEL`. Each agent uses `ChatOpenAI.with_structured_output(...)` with explicit system prompts and JSON tool/research context.

Optional Redis memory: set `REDIS_URL=redis://localhost:6379/0` (falls back to in-memory if unreachable).

## Run examples

**Single decision (CLI)** (after `pip install -e .`, `PYTHONPATH` is optional):

```bash
MOCK_LLM=true python main.py --symbol AAPL --equity 1000000
```

**Mock backtest loop** (legacy flat book, or YAML-driven symbols + `PortfolioState` from ledger):

```bash
MOCK_LLM=true python orchestrator/backtest.py --symbols AAPL,MSFT,NVDA
MOCK_LLM=true python orchestrator/backtest.py --portfolio-yaml configs/portfolios/conservative.yaml
```

**Portfolio CLI** (load, simulate, status, compare, pytest):

```bash
MOCK_LLM=true tadvisor-portfolio load --file configs/portfolios/conservative.yaml
MOCK_LLM=true tadvisor-portfolio simulate --id conservative_balanced --prices AAPL:190,MSFT:410
```

**FastAPI:**

```bash
MOCK_LLM=true uvicorn api:app --host 0.0.0.0 --port 8000
# POST /decide — JSON body matching PortfolioRequest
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

The orchestrator returns `FinalTradingDecision`:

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
- **Async:** `TradingOrchestrator.arun` / `arun_with_trace` and FastAPI use the async agent entrypoints (`aresearch`, `arisk_assess`, `adecide`).
- **Extensibility:** swap tools for real brokers/data, plug a checkpointer (e.g. LangGraph) around the researcher, or add execution callbacks via `TradingOrchestrator.record_trade`.

## Disclaimer

This repository is **educational scaffolding** with synthetic data. It is not investment advice and is not production-ready for live trading without hardening, compliance review, and real execution/risk controls.
