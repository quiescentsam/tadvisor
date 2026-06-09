# Running `decide` (BUY / SELL / HOLD)

Use the **CLI** or **HTTP API**; both are thin layers over `agents.decide`. The pipeline is a **LangGraph** graph in `agents/trading_graph.py`, with a **Coordinator** entry node in `agents/coordinator.py` and `TradingOrchestrator` in `agents/trading_orchestrator.py`.

## Graph structure

The coordinator validates `PortfolioState`, plans which agents run, then the graph routes conditionally.

```mermaid
flowchart TD
    START([START]) --> CO[coordinator]
    CO -->|invalid| REJ[coordinator_reject]
    REJ --> END([END])
    CO -->|run_market_researcher| MR[market_researcher]
    CO -->|skip research, run risk| RS[research_stub]
    MR -.->|optional| CA[competitive_analyser]
    MR --> RA[risk_advisor]
    RS --> RA
    MR -.->|skip risk| RST[risk_stub]
    RS -.-> RST
    RA -->|run_senior_trader| ST[senior_trader]
    RST -->|run_senior_trader| ST
    RA -->|skip senior| SST[senior_stub]
    RST -->|skip senior| SST
    ST --> END([END])
    SST --> END
```

| Node | Module | Role |
|------|--------|------|
| `coordinator` | `agents/coordinator.py` | Validate input; set `CoordinatorOutput` routing flags; normalize symbol |
| `coordinator_reject` | `agents/trading_graph.py` | Invalid input → stub research/risk + HOLD `final` |
| `research_stub` | `agents/coordinator.py` | Neutral `MarketResearchOutput` when research skipped |
| `risk_stub` | `agents/coordinator.py` | Conservative `RiskAssessmentOutput` when risk skipped |
| `senior_stub` | `agents/coordinator.py` | HOLD `final` when coordinator sets `run_senior_trader=false` |
| `market_researcher` | `agents/market_researcher.py` | OHLCV + sentiment tools → `research`; may invoke `competitive_analyser` |
| `competitive_analyser` | `agents/competitive_analyser.py` | **Sub-step of market_researcher** (not a graph node): peer hours/days performance → nested in `research.competitive` |
| `risk_advisor` | `agents/risk_advisor.py` | Risk tool + research (incl. optional competitive) → `risk` |
| `senior_trader` | `agents/senior_trader.py` | BUY / SELL / HOLD → `final` |

### Graph state (`TradingGraphState`)

| Field | Type | Set by |
|-------|------|--------|
| `portfolio` | `PortfolioState` | Input; symbol may be normalized by coordinator |
| `coordinator` | `CoordinatorOutput \| None` | `coordinator` |
| `research` | `MarketResearchOutput \| None` | `market_researcher` or `research_stub` or `coordinator_reject`; may include nested `competitive` |
| `risk` | `RiskAssessmentOutput \| None` | `risk_advisor` or `risk_stub` or `coordinator_reject` |
| `final` | `FinalTradingDecision \| None` | `senior_trader` or `coordinator_reject` |

Terminal state → `state_to_trace()` → `OrchestratorTrace` (includes `coordinator`).

### Coordinator validation (deterministic)

Checks include: non-empty symbol format, **live traded-ticker lookup** across exchanges in `STOCK_EXCHANGES` (Yahoo Finance; skipped when `MOCK_LLM=true`), `equity > 0`, `cash >= 0`, `cash <= equity`, `position_quantity >= 0`, fraction bounds, positive `avg_entry_price` when set. Bare symbols (e.g. `BMW`) are tried on each configured exchange in order; qualified symbols (e.g. `BMW.DE`) are validated as-is. Valid tickers populate `listed_exchange`, `traded_currency`, and normalize to the resolved Yahoo symbol.

### Coordinator routing (`MOCK_LLM=true`)

| Condition | Agents run |
|-----------|------------|
| Validation fails | `coordinator_reject` only (no LLM agents) |
| Valid, flat or new entry | Full pipeline: `market_researcher` (optional competitive sub-step) → `risk_advisor` → `senior_trader` |
| Valid, existing position + cash ≥ 40% equity + `avg_entry_price` set | Skip research: `research_stub` → `risk_advisor` → `senior_trader` |

Set `MOCK_LLM=false` to let the LLM produce `CoordinatorOutput` (same schema).

### Prompt versioning (coordinator wired; template for other agents)

Git source of truth: `prompts/manifest.yaml` + `prompts/coordinator/v1.*.txt`. Loader: `agents/prompt_loader.py`.

| `.env` | Role |
|--------|------|
| `PROMPT_SOURCE=file` | Read from git (default) |
| `PROMPT_SOURCE=langfuse` / `auto` | Fetch by `PROMPT_LANGFUSE_LABEL` (`production`); `auto` falls back to files |
| `PROMPT_VERSION` / `COORDINATOR_PROMPT_VERSION` | Select manifest version |

Sync files → Langfuse: `tadvisor prompts sync` (tags `production` on manifest `production` version). See `prompts/README.md`.

### Public entrypoints → graph execution

| Entry | Graph API | Langfuse | Memory persist |
|-------|-----------|----------|----------------|
| `decide()` / `tadvisor decide` | `_sync_graph.invoke` | Optional (rebuilt graph + coordinator span) | After full run |
| `adecide()` / `POST /decide` | `_async_graph.ainvoke` | Optional | After full run |
| `adecide_stream()` / `--stream` / `/decide/stream` | `_async_graph.astream(updates)` | Optional (rebuilt graph + coordinator span) | Before `done` event |
| `decide_with_trace` / simulator | Same as sync | Optional | After full run |

Stream events: one NDJSON line per graph node executed (e.g. `coordinator`, `market_researcher`, …, then `done`).

## CLI

```bash
MOCK_LLM=true tadvisor decide --symbol PLTR
MOCK_LLM=true tadvisor decide --symbol PLTR --equity 100000 --cash 50000 --qty 100
MOCK_LLM=true tadvisor decide --symbol PLTR --stream
```

## HTTP

```bash
curl -s -X POST http://localhost:8000/decide \
  -H 'Content-Type: application/json' \
  -d '{"equity":100000,"cash":100000,"symbol":"PLTR","position_quantity":0}'

curl -s -N -X POST http://localhost:8000/decide/stream \
  -H 'Content-Type: application/json' \
  -d '{"equity":100000,"cash":100000,"symbol":"PLTR","position_quantity":0}'
```

## Langfuse tracing

Blocking and streaming runs: root span `trading_decide`, children include `coordinator`, `market_researcher`, `risk_advisor`, `senior_trader` (stub/reject nodes are not Langfuse-wrapped). When market research invokes competitive analysis, that output is nested under `research.competitive` and may be persisted separately as `competitive_analyser`. See `langfuse/README.md`.

## Extending

- Tighten rules in `validate_portfolio` / `_plan_agents` in `agents/coordinator.py`.
- Add edges in `agents/trading_graph.py` (`add_conditional_edges`, new nodes).
- Example: `risk.safe_to_trade == false` → `senior_trader` vs `coordinator_reject`-style short circuit.
