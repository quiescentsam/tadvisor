# CLI — `tadvisor-portfolio`

Installed via `pip install -e .` as console script `tadvisor-portfolio`.

## Commands

| Command | Description |
|---------|-------------|
| `load --file PATH` | Validate YAML, register in `default_registry`, print `portfolio_id` |
| `simulate --id ID [--prices AAPL:190,...] [--reset]` | Single-pass simulation + metrics JSON |
| `status --id ID [--prices ...]` | Full `PortfolioStatus` JSON |
| `compare --ids a,b --metric max_drawdown` | Rank portfolios (lower DD is better for that metric) |
| `run-parallel --glob '.../*.yaml'` | Concurrent simulations (executor), no registry |
| `pytest [args...]` | Runs `python -m pytest tests/` |

## Examples

```bash
MOCK_LLM=true tadvisor-portfolio load --file configs/portfolios/conservative.yaml
MOCK_LLM=true tadvisor-portfolio simulate --id conservative_balanced --prices AAPL:180,MSFT:400
MOCK_LLM=true tadvisor-portfolio compare --ids conservative_balanced,aggressive_growth --metric sharpe
```
