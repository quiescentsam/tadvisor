"""Traded-ticker validation for the coordinator."""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest

os.environ.setdefault("MOCK_LLM", "true")
os.environ["LANGFUSE_TRACING"] = "false"

from agents.coordinator import validate_portfolio, _plan_agents
from schemas.agent.outputs import PortfolioState
from tools.ticker_lookup import (
    TickerLookupResult,
    candidate_symbols,
    lookup_traded_ticker,
    parse_stock_exchanges,
)


def _clear_settings() -> None:
    from config.settings import get_settings

    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_settings() -> None:
    os.environ["MOCK_LLM"] = "true"
    os.environ.pop("TICKER_VALIDATE_TRADED", None)
    os.environ.pop("STOCK_EXCHANGES", None)
    _clear_settings()
    yield
    _clear_settings()


def test_parse_stock_exchanges_deduplicates_and_skips_unknown() -> None:
    assert parse_stock_exchanges("US,DE,US,UNKNOWN,JP") == ["US", "DE", "JP"]


def test_candidate_symbols_tries_configured_exchanges() -> None:
    pairs = candidate_symbols("BMW", ["US", "DE", "UK"])
    assert pairs == [("BMW", "US"), ("BMW.DE", "DE"), ("BMW.L", "UK")]


def test_candidate_symbols_keeps_qualified_symbol() -> None:
    pairs = candidate_symbols("BMW.DE", ["US", "DE"])
    assert pairs == [("BMW.DE", "DE")]


def test_lookup_rejects_unknown_symbol() -> None:
    with patch("tools.ticker_lookup._fetch_traded_ticker") as fetch:
        fetch.return_value = TickerLookupResult(
            symbol="FAKECO",
            valid=False,
            error="symbol 'FAKECO' is not a valid traded ticker (symbol not found)",
        )
        result = lookup_traded_ticker("FAKECO", exchanges=["US"])
    assert result.valid is False
    assert "not a valid traded ticker" in result.error


def test_lookup_resolves_on_second_exchange() -> None:
    with patch("tools.ticker_lookup._fetch_traded_ticker") as fetch:
        fetch.side_effect = [
            TickerLookupResult(
                symbol="BMW",
                valid=False,
                error="symbol 'BMW' is not a valid traded ticker (symbol not found)",
            ),
            TickerLookupResult(
                symbol="BMW.DE",
                valid=True,
                exchange="XETRA",
                name="Bayerische Motoren Werke AG",
                resolved_symbol="BMW.DE",
                currency="EUR",
            ),
        ]
        result = lookup_traded_ticker("BMW", exchanges=["US", "DE"])
    assert result.valid is True
    assert result.resolved_symbol == "BMW.DE"
    assert result.exchange == "XETRA"
    assert result.exchange_code == "DE"
    assert result.currency == "EUR"


def test_validate_rejects_unknown_traded_ticker_when_enabled() -> None:
    _clear_settings()
    os.environ["MOCK_LLM"] = "false"
    os.environ["TICKER_VALIDATE_TRADED"] = "true"
    _clear_settings()

    with patch("agents.coordinator.lookup_traded_ticker") as lookup:
        lookup.return_value = TickerLookupResult(
            symbol="MGDB",
            valid=False,
            error="symbol 'MGDB' is not a valid traded ticker on configured exchanges (US, DE)",
        )
        validation = validate_portfolio(
            PortfolioState(equity=100_000, cash=100_000, symbol="MGDB")
        )

    assert any("not a valid traded ticker" in e for e in validation.errors)
    plan = _plan_agents(
        PortfolioState(equity=100_000, cash=100_000, symbol="MGDB"),
        validation,
    )
    assert plan.valid is False
    assert not plan.run_market_researcher


def test_validate_accepts_known_ticker_with_exchange() -> None:
    _clear_settings()
    os.environ["MOCK_LLM"] = "false"
    os.environ["TICKER_VALIDATE_TRADED"] = "true"
    _clear_settings()

    with patch("agents.coordinator.lookup_traded_ticker") as lookup:
        lookup.return_value = TickerLookupResult(
            symbol="AAPL",
            valid=True,
            exchange="NasdaqGS",
            name="Apple Inc.",
            resolved_symbol="AAPL",
            exchange_code="US",
            currency="USD",
        )
        validation = validate_portfolio(
            PortfolioState(equity=100_000, cash=100_000, symbol="aapl")
        )

    assert validation.errors == []
    assert validation.normalized_symbol == "AAPL"
    assert validation.listed_exchange == "NasdaqGS"
    assert validation.traded_currency == "USD"
    plan = _plan_agents(
        PortfolioState(equity=100_000, cash=100_000, symbol="aapl"),
        validation,
    )
    assert plan.valid is True
    assert plan.listed_exchange == "NasdaqGS"
    assert plan.traded_currency == "USD"
    assert "NasdaqGS" in plan.rationale
    assert "USD" in plan.rationale
