"""Shared helpers for API routes (prices map aligned to portfolio assets)."""

from __future__ import annotations

from schemas.portfolio.config import PortfolioConfigRoot


def prices_for_config(config: PortfolioConfigRoot, prices: dict[str, float]) -> dict[str, float]:
    out = {str(k).upper(): float(v) for k, v in prices.items()}
    for s in config.list_of_assets:
        out.setdefault(str(s).upper(), 100.0)
    return out
