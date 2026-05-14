"""Portfolio YAML → Pydantic validation."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from portfolio.loader import load_portfolio_config
from schemas.portfolio.config import PortfolioConfigRoot


def test_load_sample_annotated() -> None:
    root = Path(__file__).resolve().parents[1]
    cfg = load_portfolio_config(root / "portfolio" / "portfolios" / "sample_annotated.yaml")
    assert cfg.resolved_portfolio_id() == "sample_annotated_demo"
    assert cfg.position_sizing_strategy.type == "fixed_percentage"


def test_load_sample_conservative(sample_portfolio_yaml: Path) -> None:
    cfg = load_portfolio_config(sample_portfolio_yaml)
    assert cfg.resolved_portfolio_id() == "conservative_balanced"
    assert "NVDA" in cfg.list_of_assets


def test_invalid_yaml_rejected(tmp_path: Path) -> None:
    p = tmp_path / "bad.yaml"
    p.write_text("not_a_mapping: x\nalso: y\n", encoding="utf-8")
    with pytest.raises(ValueError):
        load_portfolio_config(p)


def test_extra_field_forbidden(tmp_path: Path) -> None:
    p = tmp_path / "extra.yaml"
    p.write_text(
        "\n".join(
            [
                "schema_version: 1",
                "portfolio_name: X",
                "list_of_assets: [AAPL]",
                "initial_capital: 1000",
                "position_sizing_strategy: {type: equal_weight}",
                "risk_tolerance: low",
                "max_drawdown_threshold: 0.1",
                "trade_frequency: daily",
                "rebalancing_frequency: none",
                "max_positions_allowed: 3",
                "unknown_top_level: true",
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        PortfolioConfigRoot.model_validate(yaml.safe_load(p.read_text()))
