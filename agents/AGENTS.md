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

## Langfuse tracing

With `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and (for self-hosted) `LANGFUSE_BASE_URL` set in the repo root `.env`, each decide pipeline emits a Langfuse trace: a root span `trading_decide` and child spans `market_researcher`, `risk_advisor`, and `senior_trader`. Set `LANGFUSE_TRACING=false` to turn this off in tadvisor. The Python SDK also honors `LANGFUSE_TRACING_ENABLED` (defaults to true); if that is set to `false`, nothing is exported. Settings load from the **repository root** `.env` file (next to `pyproject.toml`), not the current working directory, so `tadvisor decide` works from any folder. For export problems, set `LOG_LEVEL=DEBUG` or `LANGFUSE_DEBUG=true`. See `langfuse/README.md` for running the Langfuse server locally.

