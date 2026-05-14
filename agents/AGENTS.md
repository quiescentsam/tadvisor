# Running `decide` (BUY / SELL / HOLD)

Use the **CLI** or **HTTP API**; both are thin layers over `agents.decide`.

## CLI

From the repo root (with `.env` / LLM config as usual):

```bash
MOCK_LLM=true tadvisor decide --symbol PLTR
```

Optional book / position flags (mirrors `POST /decide` / `PortfolioState`):

```bash
MOCK_LLM=true tadvisor decide --symbol PLTR --equity 100000 --cash 50000 --qty 100
```

Same commands work as `tadvisor-portfolio decide ...` (identical entrypoint).

## HTTP (`POST /decide`)

With `uvicorn api:app` running:

```bash
curl -s -X POST http://localhost:8000/decide \
  -H 'Content-Type: application/json' \
  -d '{"equity":100000,"cash":100000,"symbol":"PLTR","position_quantity":0}'
```
