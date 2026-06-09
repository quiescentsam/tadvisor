"""Load versioned agent prompts from ``prompts/`` (git) or Langfuse (by label)."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml

from config.settings import REPO_ROOT, get_settings

logger = logging.getLogger(__name__)

PROMPTS_DIR = REPO_ROOT / "prompts"
MANIFEST_PATH = PROMPTS_DIR / "manifest.yaml"

PromptSource = Literal["file", "langfuse"]


@dataclass(frozen=True)
class AgentPromptSet:
    """Resolved system + human templates for one agent version."""

    agent: str
    version: str
    system: str
    human: str
    langfuse_name: str
    source: PromptSource


def _langchain_to_langfuse(template: str) -> str:
    """``{var}`` → ``{{var}}`` for Langfuse prompt storage."""
    return re.sub(r"(?<!\{)\{(\w+)\}(?!\})", r"{{\1}}", template)


def _langfuse_to_langchain(template: str) -> str:
    """``{{var}}`` → ``{var}`` for LangChain ``ChatPromptTemplate``."""
    return re.sub(r"\{\{(\w+)\}\}", r"{\1}", template)


@lru_cache
def _load_manifest() -> dict[str, Any]:
    if not MANIFEST_PATH.is_file():
        raise FileNotFoundError(f"Prompt manifest not found: {MANIFEST_PATH}")
    with MANIFEST_PATH.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid manifest format: {MANIFEST_PATH}")
    return data


def list_manifest_agents() -> list[str]:
    manifest = _load_manifest()
    agents = manifest.get("agents") or {}
    return sorted(agents.keys())


def _agent_config(agent: str) -> dict[str, Any]:
    manifest = _load_manifest()
    agents = manifest.get("agents") or {}
    if agent not in agents:
        raise KeyError(f"Unknown agent in prompt manifest: {agent}")
    cfg = agents[agent]
    if not isinstance(cfg, dict):
        raise ValueError(f"Invalid agent config for {agent}")
    return cfg


def _resolve_version(agent: str, version: str | None) -> str:
    settings = get_settings()
    if version:
        return version
    per_agent = {
        "coordinator": settings.coordinator_prompt_version,
    }
    override = per_agent.get(agent)
    if override:
        return override.strip()
    default = (settings.prompt_version or "").strip()
    if default:
        return default
    manifest = _load_manifest()
    return str(manifest.get("default_version") or "v1")


def _read_prompt_file(rel_path: str) -> str:
    path = PROMPTS_DIR / rel_path
    if not path.is_file():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    return path.read_text(encoding="utf-8").strip()


def load_agent_prompt_from_files(agent: str, version: str) -> AgentPromptSet:
    """Load system + human templates from git-tracked files."""
    cfg = _agent_config(agent)
    versions = cfg.get("versions") or {}
    if version not in versions:
        raise KeyError(f"Unknown prompt version {version!r} for agent {agent!r}")
    ver_cfg = versions[version]
    if not isinstance(ver_cfg, dict):
        raise ValueError(f"Invalid version config for {agent}/{version}")
    system_path = ver_cfg.get("system")
    human_path = ver_cfg.get("human")
    if not system_path or not human_path:
        raise ValueError(f"manifest must define system and human for {agent}/{version}")
    langfuse_name = str(cfg.get("langfuse_name") or f"tadvisor-{agent}")
    return AgentPromptSet(
        agent=agent,
        version=version,
        system=_read_prompt_file(str(system_path)),
        human=_read_prompt_file(str(human_path)),
        langfuse_name=langfuse_name,
        source="file",
    )


def load_agent_prompt_from_langfuse(
    agent: str,
    version: str,
    *,
    label: str | None = None,
) -> AgentPromptSet:
    """Fetch chat prompt by Langfuse label (version tag is metadata only)."""
    from config.langfuse_prompts import fetch_chat_prompt_from_langfuse

    cfg = _agent_config(agent)
    langfuse_name = str(cfg.get("langfuse_name") or f"tadvisor-{agent}")
    settings = get_settings()
    use_label = label or settings.prompt_langfuse_label
    system, human = fetch_chat_prompt_from_langfuse(langfuse_name, label=use_label)
    return AgentPromptSet(
        agent=agent,
        version=version,
        system=system,
        human=human,
        langfuse_name=langfuse_name,
        source="langfuse",
    )


def resolve_agent_prompt(agent: str, version: str | None = None) -> AgentPromptSet:
    """
    Resolve prompts per ``PROMPT_SOURCE``:

    - ``file``: always git files
    - ``langfuse``: Langfuse by label (no fallback)
    - ``auto``: Langfuse by label, fallback to files on error
    """
    ver = _resolve_version(agent, version)
    settings = get_settings()
    source = settings.prompt_source

    if source == "file":
        return load_agent_prompt_from_files(agent, ver)

    try:
        return load_agent_prompt_from_langfuse(agent, ver)
    except Exception as exc:
        if source == "langfuse":
            raise
        logger.warning(
            "Langfuse prompt fetch failed for %s (%s); falling back to files",
            agent,
            exc,
        )
        return load_agent_prompt_from_files(agent, ver)


def chat_messages_for_agent(agent: str, version: str | None = None) -> list[tuple[str, str]]:
    """LangChain ``ChatPromptTemplate`` message pairs: system + human."""
    ps = resolve_agent_prompt(agent, version)
    return [("system", ps.system), ("human", ps.human)]


def production_version_for_agent(agent: str) -> str:
    cfg = _agent_config(agent)
    return str(cfg.get("production") or _resolve_version(agent, None))


def langfuse_chat_payload(ps: AgentPromptSet) -> list[dict[str, str]]:
    """Chat messages for ``Langfuse.create_prompt`` (Langfuse variable syntax)."""
    return [
        {"role": "system", "content": _langchain_to_langfuse(ps.system)},
        {"role": "user", "content": _langchain_to_langfuse(ps.human)},
    ]


def clear_prompt_caches() -> None:
    """Tests: reload manifest after edits."""
    _load_manifest.cache_clear()
