"""Independent tests for ``agents.tools`` registry and example tools."""

from __future__ import annotations

import pytest

from agents.tools import ToolDisabledError, ToolNotFoundError, list_tools, load_manifest, run_tool
from agents.tools.registry import clear_manifest_cache


def test_list_tools_includes_echo_and_sample_off() -> None:
    clear_manifest_cache()
    ids = {m.id for m in list_tools()}
    assert "echo" in ids
    assert "sample_off" in ids


def test_load_manifest_echo() -> None:
    clear_manifest_cache()
    m = load_manifest("echo")
    assert m.enabled is True
    assert m.id == "echo"


def test_run_echo() -> None:
    clear_manifest_cache()
    assert run_tool("echo", message="hi") == {"message": "hi"}


def test_sample_off_disabled() -> None:
    clear_manifest_cache()
    m = load_manifest("sample_off")
    assert m.enabled is False
    with pytest.raises(ToolDisabledError):
        run_tool("sample_off")


def test_unknown_tool() -> None:
    clear_manifest_cache()
    with pytest.raises(ToolNotFoundError):
        load_manifest("definitely_missing_tool_xyz")
