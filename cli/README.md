# CLI — `tadvisor` / `tadvisor-portfolio`

Installed via `pip install -e .` as **`tadvisor`** and **`tadvisor-portfolio`** (same module: `cli.main:main`).

Financial terms: [docs/glossary.md](../docs/glossary.md) (e.g. [`--equity`](../docs/glossary.md#equity)).

## Commands

| Command | Description |
|---------|-------------|
| `decide [--symbol SYM] [--equity …] [--stream]` | Agent pipeline → `FinalTradingDecision` JSON, or NDJSON (one line per stage) with `--stream` |
| `load --file PATH` | Validate YAML, register in `default_registry`, print `portfolio_id` |
| `simulate --id ID [--prices AAPL:190,...] [--reset]` | Single-pass simulation + metrics JSON |
| `status --id ID [--prices ...]` | Full `PortfolioStatus` JSON |
| `compare --ids a,b --metric max_drawdown` | Rank portfolios (lower DD is better for that metric) |
| `run-parallel --glob '.../*.yaml'` | Concurrent simulations (executor), no registry |
| `pytest [args...]` | Runs `python -m pytest tests/` |
| `prompts sync [--agent NAME] [--version v1]` | Push `prompts/` files to Langfuse; label `production` on manifest production version |

## Examples

```bash
MOCK_LLM=true tadvisor decide --symbol AAPL --equity 1000000
MOCK_LLM=true tadvisor decide --symbol AAPL --stream
MOCK_LLM=true tadvisor-portfolio load --file portfolio/portfolios/conservative.yaml
MOCK_LLM=true tadvisor-portfolio simulate --id conservative_balanced --prices AAPL:180,MSFT:400
MOCK_LLM=true tadvisor-portfolio compare --ids conservative_balanced,aggressive_growth --metric sharpe
```
