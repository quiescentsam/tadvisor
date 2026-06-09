# Agent prompts (git source of truth)

Prompt text lives here as versioned files. **`manifest.yaml`** maps agents → versions → file paths.

## Layout

```
prompts/
├── manifest.yaml
├── coordinator/
│   ├── v1.system.txt
│   └── v1.human.txt
├── market_researcher/
│   ├── v1.system.txt
│   └── v1.human.txt
├── competitive_analyser/
│   ├── v1.system.txt
│   └── v1.human.txt
├── risk_advisor/
│   ├── v1.system.txt
│   └── v1.human.txt
├── senior_trader/
│   ├── v1.system.txt
│   └── v1.human.txt
└── README.md
```

Each agent uses the same structure:

- **`v1.system.txt`** — role, pipeline context, rules, what code enforces, schema instruction
- **`v1.human.txt`** — labeled JSON inputs with LangChain placeholders (e.g. `{portfolio_json}`)

## Runtime (`.env`)

| Variable | Default | Meaning |
|----------|---------|---------|
| `PROMPT_SOURCE` | `file` | `file` = read from git; `langfuse` = fetch by label; `auto` = Langfuse with file fallback |
| `PROMPT_VERSION` | `v1` | Default version when an agent has no override |
| `COORDINATOR_PROMPT_VERSION` | (empty) | Override for coordinator only |
| `PROMPT_LANGFUSE_LABEL` | `production` | Langfuse label to fetch when `PROMPT_SOURCE` is `langfuse` or `auto` |

`MOCK_LLM=true` does not call the LLM; prompts apply only when `MOCK_LLM=false`.

## Sync to Langfuse

Requires `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, and (self-hosted) `LANGFUSE_BASE_URL`.

```bash
# Push all agents in manifest; tag production versions with label "production"
tadvisor prompts sync

# One agent / version
tadvisor prompts sync --agent coordinator --version v1 --label production
```

After sync, set `PROMPT_SOURCE=langfuse` or `auto` to run from Langfuse while keeping files authoritative in git.

## Add a new version

1. Add `prompts/<agent>/v2.system.txt` and `v2.human.txt`.
2. Register under `agents.<agent>.versions` in `manifest.yaml`.
3. Set `production: v2` when ready to promote.
4. Run `tadvisor prompts sync`.
5. Point `PROMPT_VERSION` or per-agent env at `v2`.

Human templates use LangChain placeholders: `{portfolio_json}`, `{research_json}`, etc. Sync converts them to Langfuse `{{portfolio_json}}`.
