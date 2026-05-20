"""Discover agent tools, load per-tool ``tool.yaml``, and invoke ``run()`` from ``tool.py``."""

from __future__ import annotations

import importlib
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

TOOLS_ROOT = Path(__file__).resolve().parent


class ToolManifest(BaseModel):
    """Fields supported in each tool directory ``tool.yaml``."""

    id: str = Field(..., description="Stable id; must match the parent directory name.")
    enabled: bool = Field(default=True, description="When false, ``run_tool`` refuses to execute.")
    description: str = Field(default="", description="Short human-readable summary.")


class ToolNotFoundError(LookupError):
    """No tool directory / manifest for the given id."""


class ToolDisabledError(RuntimeError):
    """Manifest has ``enabled: false``."""


def _tool_dirs() -> list[Path]:
    out: list[Path] = []
    for p in sorted(TOOLS_ROOT.iterdir()):
        if not p.is_dir():
            continue
        if p.name.startswith("_") or p.name == "tests":
            continue
        manifest = p / "tool.yaml"
        if manifest.is_file():
            out.append(p)
    return out


def _manifest_path(tool_id: str) -> Path:
    return TOOLS_ROOT / tool_id / "tool.yaml"


@lru_cache
def load_manifest(tool_id: str) -> ToolManifest:
    """Load and validate ``tool.yaml`` for ``tool_id`` (directory name under ``agents/tools``)."""
    path = _manifest_path(tool_id)
    if not path.is_file():
        raise ToolNotFoundError(f"No tool manifest at {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    manifest = ToolManifest.model_validate(raw)
    if manifest.id != tool_id:
        raise ValueError(
            f"tool.yaml id {manifest.id!r} must match directory name {tool_id!r}",
        )
    return manifest


def list_tools() -> list[ToolManifest]:
    """All tools that declare a ``tool.yaml`` next to ``tool.py``."""
    manifests: list[ToolManifest] = []
    for d in _tool_dirs():
        manifests.append(load_manifest(d.name))
    return manifests


def clear_manifest_cache() -> None:
    """Drop :func:`load_manifest` cache (for tests)."""
    load_manifest.cache_clear()


def _import_run(tool_id: str):
    mod_name = f"agents.tools.{tool_id}.tool"
    mod = importlib.import_module(mod_name)
    run = getattr(mod, "run", None)
    if not callable(run):
        raise TypeError(f"{mod_name} must define a callable run(**kwargs)")
    return run


def run_tool(tool_id: str, **kwargs: Any) -> Any:
    """
    Import ``agents.tools.<tool_id>.tool`` and call ``run(**kwargs)``.

    Raises :class:`ToolNotFoundError`, :class:`ToolDisabledError`, or import/call errors.
    """
    manifest = load_manifest(tool_id)
    if not manifest.enabled:
        raise ToolDisabledError(f"Tool {tool_id!r} is disabled in tool.yaml")
    run = _import_run(tool_id)
    logger.debug("run_tool id=%s kwargs_keys=%s", tool_id, sorted(kwargs.keys()))
    return run(**kwargs)
