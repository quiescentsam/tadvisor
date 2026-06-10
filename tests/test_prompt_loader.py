"""Prompt manifest and file loader."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("MOCK_LLM", "true")

from agents.prompt_loader import (
    chat_messages_for_agent,
    clear_prompt_caches,
    langfuse_chat_payload,
    load_agent_prompt_from_files,
    production_version_for_agent,
    resolve_agent_prompt,
)
from config.settings import get_settings


def _reset() -> None:
    get_settings.cache_clear()
    clear_prompt_caches()


def test_load_coordinator_v1_from_files() -> None:
    _reset()
    ps = load_agent_prompt_from_files("coordinator", "v1")
    assert ps.agent == "coordinator"
    assert ps.version == "v1"
    assert ps.source == "file"
    assert "Coordinator agent" in ps.system
    assert "{portfolio_json}" in ps.human
    assert ps.langfuse_name == "tadvisor-coordinator"


def test_chat_messages_for_coordinator() -> None:
    _reset()
    msgs = chat_messages_for_agent("coordinator")
    assert msgs[0][0] == "system"
    assert msgs[1][0] == "human"


def test_resolve_uses_prompt_version_env(monkeypatch) -> None:
    _reset()
    monkeypatch.setenv("PROMPT_VERSION", "v1")
    monkeypatch.setenv("PROMPT_SOURCE", "file")
    get_settings.cache_clear()
    ps = resolve_agent_prompt("coordinator")
    assert ps.version == "v1"


def test_langfuse_payload_doubles_braces() -> None:
    _reset()
    ps = load_agent_prompt_from_files("coordinator", "v1")
    payload = langfuse_chat_payload(ps)
    assert payload[0]["role"] == "system"
    assert "{{portfolio_json}}" in payload[1]["content"]


def test_production_version() -> None:
    _reset()
    assert production_version_for_agent("coordinator") == "v1"


@pytest.mark.parametrize(
    ("agent", "system_snippet", "human_var"),
    [
        ("competitive_analyser", "Competitive Analyser agent", "tool_json"),
        ("coordinator", "Coordinator agent", "portfolio_json"),
        ("market_researcher", "Market Researcher agent", "tool_json"),
        ("risk_advisor", "Risk Advisor agent", "research_json"),
        ("senior_trader", "Senior Trader agent", "risk_json"),
    ],
)
def test_load_agent_v1_from_files(agent: str, system_snippet: str, human_var: str) -> None:
    _reset()
    ps = load_agent_prompt_from_files(agent, "v1")
    assert ps.agent == agent
    assert ps.version == "v1"
    assert ps.source == "file"
    assert system_snippet in ps.system
    assert "Output the structured schema exactly." in ps.system
    assert f"{{{human_var}}}" in ps.human
    assert "{search_json}" in ps.human
    assert "{maverick_mcp_json}" in ps.human
    assert ps.langfuse_name.startswith("tadvisor-")


def test_list_manifest_agents() -> None:
    _reset()
    from agents.prompt_loader import list_manifest_agents

    assert list_manifest_agents() == [
        "competitive_analyser",
        "coordinator",
        "market_researcher",
        "risk_advisor",
        "senior_trader",
    ]
