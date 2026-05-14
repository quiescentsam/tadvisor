# Portfolio YAML configurations

Each file defines **one** portfolio policy document validated by `schemas.portfolio.config.PortfolioConfigRoot` at load time (`portfolio.loader.load_portfolio_config`).

Terms: [Glossary](../../docs/glossary.md) (e.g. how [equity](../../docs/glossary.md#equity) relates to `initial_capital` and mark-to-market over time).

## Core fields

| Field | Description |
|--------|-------------|
| `schema_version` | Must be `1` |
| `portfolio_id` | Optional stable id (defaults to slug of `portfolio_name`) |
| `portfolio_name` | Human-readable name |
| `list_of_assets` | Tickers analyzed in order for the single-pass simulator |
| `initial_capital` | Starting cash |
| `position_sizing_strategy` | Discriminated union: `fixed_percentage`, `volatility_based`, `equal_weight` |
| `risk_tolerance` | `low` / `medium` / `high` or numeric in `[0, 1]` |
| `max_drawdown_threshold` | Policy threshold in `(0, 1]` |
| `stop_loss_rules` / `take_profit_rules` | Lists of rule objects (see schema) |
| `trade_frequency` | `intraday`, `daily`, `weekly`, `event_driven` |
| `rebalancing_frequency` | `none`, `daily`, `weekly`, `monthly`, `on_signal` |
| `sector_constraints` | `max_sector_weight` map, `banned_sectors` list |
| `max_positions_allowed` | Integer cap |
| `leverage` | `enabled` + `ratio` (ratio forced to `1` when disabled) |

## Advanced block

Nested under `advanced:` — transaction costs, regime tags, liquidity, shorts, hedging, macro/custom signals. See `schemas/portfolio/config.py`.

## Examples

- **`sample_annotated.yaml`** — fully commented walkthrough of every field (start here).
- `conservative.yaml` — low risk, fixed % sizing, tight costs  
- `aggressive.yaml` — higher vol sizing, leverage on, wider costs  

## CLI / API

- **CLI:** `tadvisor-portfolio load --file portfolio/portfolios/conservative.yaml`  
- **API:** `POST /portfolios/load` with `{"yaml_path": "/abs/path/to/file.yaml"}`  

The simulator applies a **single pass** over `list_of_assets` (mark → agents → apply decision). For full multi-period backtests, extend `portfolio/simulator.py` with a bar iterator.
