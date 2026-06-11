"""Coordinator: validate portfolio input and plan which agents to run."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable, RunnableLambda

from agents.llm_factory import ainvoke_with_retry, invoke_with_retry, structured_runnable
from agents.price_outlook import build_price_outlook
from agents.prompt_loader import chat_messages_for_agent
from config.settings import get_settings
from schemas.agent.outputs import (
    CoordinatorOutput,
    FinalTradingDecision,
    MarketResearchOutput,
    PortfolioState,
    RiskAssessmentOutput,
    RiskFlags,
)
from tools.ticker_lookup import lookup_traded_ticker
from tools.internet_search import internet_search_json_for_agent
from tools.maverick_context import maverick_mcp_json_for_agent

logger = logging.getLogger(__name__)

_SYMBOL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9.\-]{0,15}$")


@dataclass(frozen=True)
class PortfolioValidation:
    errors: list[str]
    normalized_symbol: str = ""
    listed_exchange: str = ""
    traded_currency: str = ""


def validate_portfolio(portfolio: PortfolioState) -> PortfolioValidation:
    """Deterministic input checks before any agent runs."""
    errors: list[str] = []
    symbol = (portfolio.symbol or "").strip()
    normalized = symbol.upper()
    listed_exchange = ""
    traded_currency = ""

    if not symbol:
        errors.append("symbol is required")
    elif not _SYMBOL_RE.match(symbol):
        errors.append(f"symbol '{symbol}' has invalid format")
    elif get_settings().ticker_validation_enabled():
        lookup = lookup_traded_ticker(
            symbol,
            timeout=get_settings().ticker_lookup_timeout,
        )
        if not lookup.valid:
            errors.append(lookup.error or f"symbol '{symbol}' is not a valid traded ticker")
        else:
            normalized = lookup.resolved_symbol or lookup.symbol
            listed_exchange = lookup.exchange
            traded_currency = lookup.currency
            if lookup.exchange or lookup.currency:
                logger.info(
                    "Ticker validated input=%s resolved=%s exchange=%s currency=%s name=%s",
                    lookup.symbol,
                    normalized,
                    lookup.exchange or "-",
                    lookup.currency or "-",
                    lookup.name,
                )

    if portfolio.equity <= 0:
        errors.append("equity must be positive")
    if portfolio.cash < 0:
        errors.append("cash cannot be negative")
    if portfolio.cash > portfolio.equity * 1.001:
        errors.append("cash cannot exceed equity")
    if portfolio.position_quantity < 0:
        errors.append("position_quantity cannot be negative")
    if not 0 < portfolio.max_position_fraction <= 1:
        errors.append("max_position_fraction must be in (0, 1]")
    if not 0 < portfolio.risk_budget_fraction <= 1:
        errors.append("risk_budget_fraction must be in (0, 1]")
    if portfolio.position_quantity > 0 and portfolio.avg_entry_price is not None:
        if portfolio.avg_entry_price <= 0:
            errors.append("avg_entry_price must be positive when set")
    return PortfolioValidation(
        errors=errors,
        normalized_symbol=normalized,
        listed_exchange=listed_exchange,
        traded_currency=traded_currency,
    )


def _venue_label(exchange: str, currency: str) -> str:
    parts: list[str] = []
    if exchange:
        parts.append(f"listed on {exchange}")
    if currency:
        parts.append(f"traded in {currency}")
    return ", ".join(parts)


def _plan_agents(portfolio: PortfolioState, validation: PortfolioValidation) -> CoordinatorOutput:
    """Mock routing: full pipeline when valid; reject path when not."""
    symbol = validation.normalized_symbol or (portfolio.symbol or "").strip().upper()
    if validation.errors:
        return CoordinatorOutput(
            valid=False,
            validation_errors=validation.errors,
            normalized_symbol=symbol,
            listed_exchange=validation.listed_exchange,
            traded_currency=validation.traded_currency,
            run_market_researcher=False,
            run_risk_advisor=False,
            run_senior_trader=False,
            rationale="Input validation failed; downstream agents skipped.",
        )

    run_research = True
    run_risk = True
    run_senior = True
    rationale = "Valid input: run full research → risk → senior pipeline."
    if validation.listed_exchange or validation.traded_currency:
        venue = _venue_label(validation.listed_exchange, validation.traded_currency)
        rationale = f"Valid input ({symbol} {venue}): run full research → risk → senior pipeline."

    # Need-based shortcut: large cash buffer + existing position → skip fresh research.
    if (
        portfolio.position_quantity > 0
        and portfolio.cash >= portfolio.equity * 0.4
        and portfolio.avg_entry_price is not None
    ):
        run_research = False
        rationale = (
            "Valid input: existing position with ample cash; "
            "skip market_researcher, run risk_advisor → senior_trader."
        )
        if validation.listed_exchange or validation.traded_currency:
            venue = _venue_label(validation.listed_exchange, validation.traded_currency)
            rationale = (
                f"Valid input ({symbol} {venue}): existing position with ample cash; "
                "skip market_researcher, run risk_advisor → senior_trader."
            )

    return CoordinatorOutput(
        valid=True,
        validation_errors=[],
        normalized_symbol=symbol,
        listed_exchange=validation.listed_exchange,
        traded_currency=validation.traded_currency,
        run_market_researcher=run_research,
        run_risk_advisor=run_risk,
        run_senior_trader=run_senior,
        rationale=rationale,
    )


def _mock_coordinate(portfolio: PortfolioState) -> CoordinatorOutput:
    validation = validate_portfolio(portfolio)
    out = _plan_agents(portfolio, validation)
    logger.info(
        "Coordinator mock valid=%s research=%s risk=%s senior=%s symbol=%s exchange=%s currency=%s",
        out.valid,
        out.run_market_researcher,
        out.run_risk_advisor,
        out.run_senior_trader,
        out.normalized_symbol,
        out.listed_exchange or "-",
        out.traded_currency or "-",
    )
    return out


def _coordinate_portfolio(portfolio: PortfolioState) -> CoordinatorOutput:
    """Validate deterministically; use mock routing or LLM only when valid."""
    validation = validate_portfolio(portfolio)
    if validation.errors:
        return _plan_agents(portfolio, validation)
    settings = get_settings()
    if settings.mock_llm:
        return _plan_agents(portfolio, validation)
    portfolio_json = json.dumps(portfolio.model_dump(mode="json"), indent=2)
    search_json = internet_search_json_for_agent("coordinator", portfolio.symbol)
    maverick_mcp_json = maverick_mcp_json_for_agent("coordinator", portfolio.symbol)
    chain = _llm_chain()
    out = invoke_with_retry(
        chain,
        {
            "portfolio_json": portfolio_json,
            "search_json": search_json,
            "maverick_mcp_json": maverick_mcp_json,
        },
    )
    return out.model_copy(
        update={
            "normalized_symbol": validation.normalized_symbol or out.normalized_symbol,
            "listed_exchange": validation.listed_exchange or out.listed_exchange,
            "traded_currency": validation.traded_currency or out.traded_currency,
        }
    )


def stub_market_research(portfolio: PortfolioState) -> MarketResearchOutput:
    """Neutral research placeholder when coordinator skips market_researcher."""
    symbol = (portfolio.symbol or "UNKNOWN").strip().upper()
    return MarketResearchOutput(
        symbol=symbol,
        trend="neutral",
        technical_signals=["coordinator_stub"],
        sentiment_score=0.0,
        key_levels={},
        recent_bars=[],
        notes="Stub research: coordinator skipped market_researcher for this turn.",
    )


def stub_risk_assessment(portfolio: PortfolioState) -> RiskAssessmentOutput:
    """Conservative risk placeholder when coordinator skips risk_advisor."""
    return RiskAssessmentOutput(
        max_allowed_size_fraction=portfolio.max_position_fraction,
        recommended_size_fraction=0.0,
        volatility_estimate=0.0,
        drawdown_estimate=0.0,
        flags=RiskFlags(),
        safe_to_trade=False,
        rationale="Stub risk: coordinator skipped risk_advisor for this turn.",
    )


def stub_senior_decision(
    portfolio: PortfolioState,
    research: MarketResearchOutput,
    risk: RiskAssessmentOutput,
    coordinator: CoordinatorOutput,
) -> FinalTradingDecision:
    """HOLD placeholder when coordinator skips senior_trader."""
    reason = "Coordinator skipped senior_trader for this turn."
    if coordinator.rationale:
        reason = f"{reason} {coordinator.rationale}"
    return FinalTradingDecision(
        decision="HOLD",
        confidence=0.85,
        reasoning=reason,
        risk_summary=risk.rationale,
        market_summary=research.notes or f"{research.symbol} trend={research.trend}",
        price_outlook=build_price_outlook(
            portfolio.symbol,
            research=research,
            base_confidence=0.85,
        ),
    )


def build_reject_decision(
    portfolio: PortfolioState,
    coordinator: CoordinatorOutput,
) -> FinalTradingDecision:
    """Terminal HOLD when validation fails."""
    err = "; ".join(coordinator.validation_errors) or "validation failed"
    return FinalTradingDecision(
        decision="HOLD",
        confidence=0.9,
        reasoning=f"Coordinator rejected input: {err}",
        risk_summary="No risk assessment (input invalid).",
        market_summary=f"No market research ({portfolio.symbol}).",
        price_outlook=build_price_outlook(portfolio.symbol, base_confidence=0.9),
    )


def _llm_chain() -> Runnable[dict[str, Any], CoordinatorOutput]:
    messages = chat_messages_for_agent("coordinator")
    prompt = ChatPromptTemplate.from_messages(messages)
    return prompt | structured_runnable(CoordinatorOutput)


def build_coordinator_runnable() -> Runnable[dict[str, Any], CoordinatorOutput]:
    """Input: { \"portfolio\": PortfolioState }."""

    def branch(inputs: dict[str, Any]) -> CoordinatorOutput:
        portfolio: PortfolioState = inputs["portfolio"]
        return _coordinate_portfolio(portfolio)

    return RunnableLambda(branch)


async def acoordinate(portfolio: PortfolioState) -> CoordinatorOutput:
    validation = validate_portfolio(portfolio)
    if validation.errors:
        return _plan_agents(portfolio, validation)
    settings = get_settings()
    if settings.mock_llm:
        return _plan_agents(portfolio, validation)
    portfolio_json = json.dumps(portfolio.model_dump(mode="json"), indent=2)
    search_json = internet_search_json_for_agent("coordinator", portfolio.symbol)
    maverick_mcp_json = maverick_mcp_json_for_agent("coordinator", portfolio.symbol)
    chain = _llm_chain()
    out = await ainvoke_with_retry(
        chain,
        {
            "portfolio_json": portfolio_json,
            "search_json": search_json,
            "maverick_mcp_json": maverick_mcp_json,
        },
    )
    return out.model_copy(
        update={
            "normalized_symbol": validation.normalized_symbol or out.normalized_symbol,
            "listed_exchange": validation.listed_exchange or out.listed_exchange,
            "traded_currency": validation.traded_currency or out.traded_currency,
        }
    )
