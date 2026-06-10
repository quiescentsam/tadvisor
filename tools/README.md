# Tools

Deterministic helpers used by the trading agent pipeline. Most tools run **in code before the LLM**; results are serialized to JSON and injected into agent prompts (`tool_json`, `search_json`, `maverick_mcp_json`).

There are two tool locations in this repo:

| Location | Purpose |
|----------|---------|
| **`tools/`** (this folder) | Core market, search, validation, and MCP clients used by agents |
| **`agents/tools/`** | Optional YAML-manifest plugins (`tool.yaml` + `run()`); see `agents/tools/registry.py` and `tadvisor tools` CLI |

---

## How agents use tools

Agents do not call tools mid-generation today. Each agent stage:

1. Gathers tool output synchronously (or via MCP HTTP).
2. Passes JSON into the prompt template.
3. Returns structured Pydantic output from the LLM (or mock heuristics when `MOCK_LLM=true`).

```text
coordinator / market_researcher / …
    → gather tools + search + Maverick MCP
    → LLM prompt (JSON blocks)
    → structured output
```

When `MOCK_LLM=true`, mock/synthetic tool data is used and live APIs (Yahoo, web search, Maverick MCP) are skipped unless noted below.

---

## Built-in LangChain tools

| Module | Tool | Used by | Notes |
|--------|------|---------|-------|
| `market_data.py` | `market_data_tool` | `market_researcher` | Mock OHLCV bars |
| `news_sentiment.py` | `news_sentiment_tool` | `market_researcher` | Mock headlines + sentiment score |
| `competitor_analysis.py` | `competitor_analysis_tool` | `competitive_analyser` | Mock peer hours/days % change |
| `risk_calculator.py` | `risk_calculator_tool` | `risk_advisor` | Mock vol / drawdown / leverage proxies |
| `ticker_lookup.py` | `lookup_traded_ticker()` | `coordinator` | Live Yahoo Finance chart lookup; multi-exchange via `STOCK_EXCHANGES` |

Import surface for LangChain `@tool` runnables:

```python
from tools import market_data_tool, news_sentiment_tool, risk_calculator_tool, web_search_tool
```

---

## Internet search (all agents)

| Module | Entry points |
|--------|----------------|
| `web_search.py` | `run_web_search()`, `web_search_tool` — provider dispatch |
| `internet_search.py` | `gather_internet_search()`, `internet_search_json_for_agent(agent, symbol)` |

Each agent gets a role-specific query (e.g. market news vs risk vs trading outlook). Results appear in prompts as `{search_json}`.

### Configuration (`.env`)

| Variable | Default | Description |
|----------|---------|-------------|
| `WEB_SEARCH_ENABLED` | `true` | Set `false` to skip live search |
| `WEB_SEARCH_PROVIDER` | `duckduckgo` | `duckduckgo`, `tavily`, or `serper` |
| `WEB_SEARCH_MAX_RESULTS` | `5` | Capped at 10 |
| `WEB_SEARCH_TIMEOUT` | `10.0` | HTTP timeout (API providers) |
| `TAVILY_API_KEY` | — | Required for `tavily` |
| `SERPER_API_KEY` | — | Required for `serper` |

DuckDuckGo uses the [`ddgs`](https://pypi.org/project/ddgs/) package (no API key).

Mock rows are returned when `MOCK_LLM=true` or `WEB_SEARCH_ENABLED=false`.

---

## Maverick MCP (all agents)

Integration with [MaverickMCP](https://github.com/wshobson/maverick-mcp) — external stock analysis MCP server (technicals, sentiment, screening, risk).

| Module | Role |
|--------|------|
| `maverick_mcp_client.py` | Streamable HTTP MCP client (`mcp` SDK); one session per batch |
| `maverick_context.py` | Per-agent tool plans → `maverick_mcp_json_for_agent(agent, symbol)` |

### Per-agent Maverick tools

| Agent | MCP tools invoked |
|-------|-------------------|
| `coordinator` | `get_stock_info` |
| `market_researcher` | `get_full_technical_analysis`, `get_news_sentiment`, `fetch_stock_data` |
| `competitive_analyser` | `compare_tickers`, `get_maverick_stocks` |
| `risk_advisor` | `risk_adjusted_analysis` |
| `senior_trader` | `get_full_technical_analysis`, `risk_adjusted_analysis` |

### Running Maverick MCP

Maverick runs as a **separate process** (not bundled with tadvisor):

```bash
git clone https://github.com/wshobson/maverick-mcp.git
cd maverick-mcp
uv sync
cp .env.example .env   # TIINGO_API_KEY required
make dev               # http://localhost:8003/mcp/
curl http://localhost:8003/health
```

### Configuration (`.env`)

| Variable | Default | Description |
|----------|---------|-------------|
| `MAVERICK_MCP_ENABLED` | `true` | Set `false` to use mock payloads only |
| `MAVERICK_MCP_URL` | `http://localhost:8003/mcp` | Streamable HTTP endpoint |
| `MAVERICK_MCP_TIMEOUT` | `60.0` | Per-tool read timeout (seconds) |

If the server is down, tools return `{"error": "...", "hint": "..."}` in `maverick_mcp_json` and the pipeline continues.

Mock payloads are used when `MOCK_LLM=true` or `MAVERICK_MCP_ENABLED=false`.

---

## Ticker validation

`tools/ticker_lookup.py` validates symbols before the coordinator LLM runs:

- Bare symbols (e.g. `BMW`) are tried on each exchange in `STOCK_EXCHANGES` (Yahoo suffix map in `EXCHANGE_SUFFIXES`).
- Qualified symbols (e.g. `BMW.DE`) are validated as-is.
- Populates `listed_exchange`, `traded_currency`, and `normalized_symbol` on success.

| Variable | Default |
|----------|---------|
| `TICKER_VALIDATE_TRADED` | `true` |
| `TICKER_LOOKUP_TIMEOUT` | `5.0` |
| `STOCK_EXCHANGES` | `US,UK,DE,JP,…` |

Skipped when `MOCK_LLM=true` unless you force validation in settings.

---

## Langfuse tool traces

When `LANGFUSE_TRACING=true` and credentials are set, each tool execution is recorded as a Langfuse **`tool`** observation with **input** and **output**, nested under the active agent span:

```
trading_decide
├── coordinator
│   ├── ticker_lookup
│   ├── web_search
│   └── maverick:get_stock_info
├── market_researcher
│   ├── market_data
│   ├── news_sentiment
│   ├── web_search
│   ├── maverick:get_full_technical_analysis
│   └── …
```

Implementation: `config/langfuse_tracing.trace_tool_call()` (sync) and `trace_tool_call_async()` (Maverick MCP).

---

## Tests

```bash
pytest tests/test_web_search.py tests/test_maverick_mcp.py tests/test_ticker_lookup.py -q
```

---

## Adding a new core tool

1. Add `tools/my_tool.py` with a `@tool` or plain function returning JSON-serializable dicts.
2. Call it from the relevant agent module before `invoke_with_retry` / `ainvoke_with_retry`.
3. Add a placeholder to the agent’s prompt human template under `prompts/<agent>/`.
4. Register in `prompts/manifest.yaml` and run `tadvisor prompts sync` if using Langfuse.

For optional CLI-discoverable plugins, use `agents/tools/<id>/tool.yaml` + `tool.py` instead.
