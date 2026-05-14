# TAdvisor User Guide

This guide walks through **install → single decision → portfolio YAML → API → tests**. For architecture and repo layout, see the root [README.md](../README.md). Financial terms: [glossary.md](glossary.md) ([equity](glossary.md#equity)).

---

## 1. Prerequisites

- **Python 3.11+** (see `pyproject.toml`).
- A virtual environment is strongly recommended.

---

## 2. Installation

From the repository root:

```bash
python3.11 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -e .
cp .env.example .env
```

This installs the **`tadvisor`** and **`tadvisor-portfolio`** CLIs (same `cli.main:main`; see `pyproject.toml` `[project.scripts]`).

---

## 3. Mock vs live LLM

| Mode | When to use | Configuration |
|------|-------------|----------------|
| **Mock** | CI, local demos, no API keys | `.env`: `MOCK_LLM=true` (default in examples) |
| **Live** | Real model calls | `MOCK_LLM=false`, set `OPENAI_API_KEY`, optional `OPENAI_MODEL` |

Keep **`MOCK_LLM=true`** until you are ready to pay for tokens and handle failures.

---

## 4. One-shot trading decision

### 4.1 CLI (`decide` subcommand)

```bash
MOCK_LLM=true tadvisor decide --symbol AAPL --equity 1000000
```

`--equity` sets [account equity](glossary.md#equity) on the request. Prints a JSON `FinalTradingDecision` (`BUY` / `SELL` / `HOLD`, confidence, summaries).

### 4.2 HTTP API (`/decide`)

Start the server:

```bash
MOCK_LLM=true uvicorn api:app --host 127.0.0.1 --port 8000
```

Example request (fields mirror `PortfolioState`):

```bash
curl -s -X POST http://127.0.0.1:8000/decide \
  -H "Content-Type: application/json" \
  -d '{
    "equity": 1000000,
    "cash": 1000000,
    "symbol": "AAPL",
    "position_quantity": 0,
    "max_position_fraction": 0.2,
    "risk_budget_fraction": 0.05
  }'
```

`equity` in the JSON body is [account equity](glossary.md#equity), same meaning as `--equity` on the CLI.

Health check: `GET http://127.0.0.1:8000/health`.

---

## 5. Portfolio YAML workflow

Portfolios are **one YAML file per strategy**, validated by Pydantic (`schemas/portfolio/config.py`). Examples live under `portfolio/portfolios/`.

**Field reference, schema notes, and a fully commented sample:** [portfolio/portfolios/README.md](../portfolio/portfolios/README.md), [sample_annotated.yaml](../portfolio/portfolios/sample_annotated.yaml).

### 5.1 CLI (`tadvisor-portfolio`)

Use paths relative to your current working directory (or absolute paths).

**Load** (validate + register in the in-process registry; prints `portfolio_id`):

```bash
MOCK_LLM=true tadvisor-portfolio load --file portfolio/portfolios/conservative.yaml
```

**Simulate** (single pass over `list_of_assets`; optional explicit prices):

```bash
MOCK_LLM=true tadvisor-portfolio simulate --id conservative_balanced \
  --prices AAPL:190,MSFT:410
```

Omitted tickers default to **100.0** for marking and fills.

**Status** (full `PortfolioStatus` JSON: cash, positions, PnL, drawdown, trades, agent steps):

```bash
MOCK_LLM=true tadvisor-portfolio status --id conservative_balanced \
  --prices AAPL:190,MSFT:410
```

**Compare** registered portfolios on a metric (`max_drawdown` sorts best = lowest; `sharpe` / `total_return` / `final_equity` sort high to low):

```bash
MOCK_LLM=true tadvisor-portfolio compare \
  --ids conservative_balanced,aggressive_growth \
  --metric sharpe \
  --prices NVDA:900,AMD:170,AAPL:190,MSFT:410
```

**Parallel YAML runs** (does not use the registry; spins one sim per file):

```bash
MOCK_LLM=true tadvisor-portfolio run-parallel --glob 'portfolio/portfolios/*.yaml'
```

More CLI detail: [cli/README.md](../cli/README.md).

### 5.2 Ledger and simulation semantics

How the book is updated and what “single pass” means: [portfolio/README.md](../portfolio/README.md).

---

## 6. Portfolio HTTP API

The server uses a **process-wide** `default_registry` (same Python process as `uvicorn`). Loading in the API does **not** populate the CLI’s registry in another terminal process.

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/portfolios` | List registered `portfolio_id`s |
| `POST` | `/portfolios/load` | Body: `{"yaml_path": "/absolute/or/relative/path.yaml"}` |
| `POST` | `/portfolios/{portfolio_id}/simulate` | Body: `{"prices": {"AAPL": 190}, "reset": false}` |
| `POST` | `/portfolios/{portfolio_id}/status` | Body: `{"prices": {...}, "reset": false}` (prices can be empty; defaults apply) |
| `POST` | `/portfolios/compare` | Body: `{"portfolio_ids": ["a","b"], "prices": {}, "metric": "max_drawdown"}` |
| `GET` | `/portfolios/{portfolio_id}/memory` | Deques for trades / decisions / agent outputs for that portfolio’s store |

Example load + simulate:

```bash
curl -s -X POST http://127.0.0.1:8000/portfolios/load \
  -H "Content-Type: application/json" \
  -d "{\"yaml_path\": \"$(pwd)/portfolio/portfolios/conservative.yaml\"}"

curl -s -X POST http://127.0.0.1:8000/portfolios/conservative_balanced/simulate \
  -H "Content-Type: application/json" \
  -d '{"prices": {"AAPL": 190, "MSFT": 410}, "reset": true}'
```

---

## 7. Simple backtest script

Legacy multi-symbol loop (optional YAML for symbols + ledger-backed `PortfolioState`):

```bash
MOCK_LLM=true python -m portfolio.backtest --symbols AAPL,MSFT,NVDA
MOCK_LLM=true python -m portfolio.backtest --portfolio-yaml portfolio/portfolios/conservative.yaml
```

Full agent + fill loop for tests and metrics: use **`tadvisor-portfolio simulate`** or `portfolio.simulator.run_single_pass_simulation` in code.

---

## 8. Tests

```bash
MOCK_LLM=true python -m pytest tests/ -q
# or
MOCK_LLM=true tadvisor-portfolio pytest
```

Details: [tests/README.md](../tests/README.md).

---

## 9. Optional Redis memory

If `REDIS_URL` is set in `.env`, the default memory factory may use Redis (see `agents/memory/store.py`). Portfolio registry paths use a **dedicated `InMemoryStore` per portfolio** regardless, so portfolio-scoped traces stay in-process unless you extend the design.

---

## 10. Disclaimer

Educational scaffold with synthetic / mock data. Not investment advice; not production-ready for live trading without your own execution, risk, and compliance controls.

---

## Further reading

| Topic | Document |
|--------|----------|
| Repo overview | [README.md](../README.md) |
| YAML fields | [portfolio/portfolios/README.md](../portfolio/portfolios/README.md) |
| Portfolio package | [portfolio/README.md](../portfolio/README.md) |
| CLI reference | [cli/README.md](../cli/README.md) |
| Tests | [tests/README.md](../tests/README.md) |
