"""Load and validate portfolio YAML files."""

from __future__ import annotations

from pathlib import Path

import yaml

from schemas.portfolio_config import PortfolioConfigRoot


def load_portfolio_config(path: str | Path) -> PortfolioConfigRoot:
    raw = Path(path).read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    if not isinstance(data, dict):
        raise ValueError(f"Portfolio YAML must be a mapping: {path}")
    return PortfolioConfigRoot.model_validate(data)


def load_portfolio_configs_glob(pattern: str) -> list[PortfolioConfigRoot]:
    from glob import glob

    paths = sorted(glob(pattern))
    return [load_portfolio_config(p) for p in paths]
