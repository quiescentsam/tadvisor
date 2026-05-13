"""Process-wide default registry for API and CLI (same interpreter only)."""

from __future__ import annotations

from portfolio.registry import PortfolioRuntimeRegistry

default_registry = PortfolioRuntimeRegistry()
