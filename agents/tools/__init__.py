"""Agent-scoped tools: one subdirectory per tool with a ``tool.yaml`` manifest.

Use :func:`list_tools`, :func:`load_manifest`, and :func:`run_tool` to discover and
invoke implementations. Agents are not wired here yet; verify with CLI or pytest.

CLI (from repo root): ``tadvisor tools list`` / ``tadvisor tools run <id> --json '{{...}}'``.
"""

from __future__ import annotations

from agents.tools.registry import (
    ToolDisabledError,
    ToolNotFoundError,
    list_tools,
    load_manifest,
    run_tool,
)

__all__ = [
    "ToolDisabledError",
    "ToolNotFoundError",
    "list_tools",
    "load_manifest",
    "run_tool",
]
