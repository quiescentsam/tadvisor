# Tests

Financial vocabulary: [docs/glossary.md](../docs/glossary.md).

## Running

```bash
MOCK_LLM=true python -m pytest tests/ -q
```

Or after `pip install -e .`:

```bash
tadvisor-portfolio pytest
```

## Layout

| File | Purpose |
|------|---------|
| `conftest.py` | Sets `MOCK_LLM=true`, shared fixtures |
| `test_smoke.py` | Legacy unittest smoke on `agents.decide` |
| `test_portfolio_config.py` | YAML load + Pydantic `extra=forbid` |
| `test_ledger.py` | Ledger BUY/SELL without LLM |
| `test_simulator.py` | Full single-pass sim + memory snapshot |

## Principles

- **Deterministic agents:** `MOCK_LLM` keeps CI free of network keys.  
- **Isolation:** simulations attach a fresh `InMemoryStore` and `portfolio_id` per run.  
- **Config contracts:** invalid YAML and forbidden extra keys must fail fast.
