"""Pytest fixtures (MOCK_LLM, sample paths)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session", autouse=True)
def mock_llm() -> None:
    os.environ.setdefault("MOCK_LLM", "true")


@pytest.fixture(autouse=True)
def ledger_persist_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Avoid writing CSV ledgers during unrelated tests."""
    monkeypatch.setenv("LEDGER_PERSIST", "false")
    from config.settings import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def sample_portfolio_yaml() -> Path:
    return _ROOT / "portfolio" / "portfolios" / "conservative.yaml"
