"""Langfuse prompt sync and fetch (files in git remain source of truth)."""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)


def _sync_langfuse_env() -> None:
    from config.settings import get_settings

    s = get_settings()
    if s.langfuse_public_key:
        os.environ["LANGFUSE_PUBLIC_KEY"] = s.langfuse_public_key.strip()
    if s.langfuse_secret_key:
        os.environ["LANGFUSE_SECRET_KEY"] = s.langfuse_secret_key.strip()
    if s.langfuse_base_url:
        os.environ["LANGFUSE_BASE_URL"] = s.langfuse_base_url.strip().rstrip("/")


def get_langfuse_api_client() -> Any:
    """
    Langfuse client for prompt API (does not require ``LANGFUSE_TRACING``).
    Raises if keys are missing.
    """
    from config.settings import get_settings

    s = get_settings()
    pk = (s.langfuse_public_key or "").strip()
    sk = (s.langfuse_secret_key or "").strip()
    if not pk or not sk:
        raise RuntimeError(
            "LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are required for prompt sync/fetch"
        )
    _sync_langfuse_env()
    try:
        from langfuse import get_client

        return get_client()
    except ImportError as exc:
        raise RuntimeError("Install langfuse: pip install langfuse") from exc


def _langfuse_to_langchain(template: str) -> str:
    import re

    return re.sub(r"\{\{(\w+)\}\}", r"{\1}", template)


def _extract_system_human(messages: list[Any]) -> tuple[str, str]:
    system = ""
    human = ""
    for msg in messages:
        if isinstance(msg, dict):
            role = str(msg.get("role", "")).lower()
            content = str(msg.get("content", ""))
        else:
            role = str(getattr(msg, "role", "")).lower()
            content = str(getattr(msg, "content", ""))
        if role == "system":
            system = content
        elif role in ("user", "human"):
            human = content
    if not system or not human:
        raise ValueError("Langfuse chat prompt must include system and user messages")
    return _langfuse_to_langchain(system), _langfuse_to_langchain(human)


def fetch_chat_prompt_from_langfuse(name: str, *, label: str) -> tuple[str, str]:
    """Return (system, human) LangChain templates from a Langfuse chat prompt."""
    client = get_langfuse_api_client()
    prompt_client = client.get_prompt(name, label=label, type="chat")
    raw = getattr(prompt_client, "prompt", None)
    if raw is None:
        raise ValueError(f"Langfuse prompt {name!r} has no content")
    if isinstance(raw, str):
        raise ValueError(f"Langfuse prompt {name!r} is text type; expected chat")
    return _extract_system_human(list(raw))


def sync_prompt_to_langfuse(
    *,
    name: str,
    messages: list[dict[str, str]],
    version_tag: str,
    agent: str,
    labels: list[str],
    commit_message: str,
) -> int:
    """
    Create a new Langfuse prompt version from git files.
    Returns the Langfuse version number.
    """
    client = get_langfuse_api_client()
    result = client.create_prompt(
        name=name,
        type="chat",
        prompt=messages,
        labels=labels,
        tags=[agent, version_tag],
        config={"git_version": version_tag, "agent": agent},
        commit_message=commit_message,
    )
    ver = int(getattr(result, "version", 0) or 0)
    logger.info(
        "Langfuse prompt %s version=%s labels=%s tags=[%s, %s]",
        name,
        ver,
        labels,
        agent,
        version_tag,
    )
    return ver
