"""Look up whether a ticker symbol is actively traded."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from config.langfuse_tracing import trace_tool_call

logger = logging.getLogger(__name__)

_YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
_USER_AGENT = "tadvisor/0.1 (ticker validation)"

# Yahoo Finance suffix per exchange code (empty = US bare symbol).
EXCHANGE_SUFFIXES: dict[str, str] = {
    "US": "",
    "NYSE": "",
    "NASDAQ": "",
    "UK": ".L",
    "LSE": ".L",
    "DE": ".DE",
    "XETRA": ".DE",
    "JP": ".T",
    "TSE": ".T",
    "HK": ".HK",
    "FR": ".PA",
    "EPA": ".PA",
    "NL": ".AS",
    "AMS": ".AS",
    "CH": ".SW",
    "SWX": ".SW",
    "AU": ".AX",
    "ASX": ".AX",
    "CA": ".TO",
    "TSX": ".TO",
    "IN": ".NS",
    "NSE": ".NS",
    "BSE": ".BO",
    "SG": ".SI",
    "MX": ".MX",
    "BR": ".SA",
}

_QUALIFIED_SUFFIXES = frozenset(v for v in EXCHANGE_SUFFIXES.values() if v)

_valid_ticker_cache: dict[str, TickerLookupResult] = {}
_invalid_ticker_cache: set[str] = set()


@dataclass(frozen=True)
class TickerLookupResult:
    symbol: str
    valid: bool
    exchange: str = ""
    name: str = ""
    error: str = ""
    resolved_symbol: str = ""
    exchange_code: str = ""
    currency: str = ""


def parse_stock_exchanges(raw: str) -> list[str]:
    """Parse ``STOCK_EXCHANGES`` env value into ordered, deduplicated codes."""
    if not (raw or "").strip():
        return ["US"]
    seen: set[str] = set()
    out: list[str] = []
    for part in raw.split(","):
        code = part.strip().upper()
        if not code or code in seen:
            continue
        if code not in EXCHANGE_SUFFIXES:
            logger.warning("Unknown STOCK_EXCHANGES code %r; skipping", code)
            continue
        seen.add(code)
        out.append(code)
    return out or ["US"]


def candidate_symbols(symbol: str, exchanges: list[str]) -> list[tuple[str, str]]:
    """
    Build Yahoo symbols to try as ``(yahoo_symbol, exchange_code)`` pairs.

    Fully qualified symbols (e.g. ``BMW.DE``) are tried as-is only.
    """
    bare = (symbol or "").strip().upper()
    if not bare:
        return []

    if _is_qualified_symbol(bare):
        code = _exchange_code_for_qualified(bare) or "US"
        return [(bare, code)]

    seen: set[str] = set()
    pairs: list[tuple[str, str]] = []
    for code in exchanges:
        suffix = EXCHANGE_SUFFIXES.get(code, "")
        yahoo = bare if not suffix else f"{bare}{suffix}"
        if yahoo in seen:
            continue
        seen.add(yahoo)
        pairs.append((yahoo, code))
    return pairs


def lookup_traded_ticker(
    symbol: str,
    *,
    timeout: float = 5.0,
    exchanges: list[str] | None = None,
) -> TickerLookupResult:
    """
    Return whether ``symbol`` resolves to a tradable instrument on Yahoo Finance.

    When ``symbol`` has no exchange suffix, each configured exchange is tried in
    order until a match is found. Successful and definitively-not-found lookups
    are cached for the process lifetime. Transient network failures are not cached.
    """
    return trace_tool_call(
        "ticker_lookup",
        {
            "symbol": (symbol or "").strip().upper(),
            "timeout": timeout,
            "exchanges": exchanges,
        },
        lambda: _lookup_traded_ticker_impl(symbol, timeout=timeout, exchanges=exchanges),
    )


def _lookup_traded_ticker_impl(
    symbol: str,
    *,
    timeout: float = 5.0,
    exchanges: list[str] | None = None,
) -> TickerLookupResult:
    normalized = (symbol or "").strip().upper()
    if not normalized:
        return TickerLookupResult(symbol="", valid=False, error="symbol is required")
    if normalized in _valid_ticker_cache:
        return _valid_ticker_cache[normalized]
    if normalized in _invalid_ticker_cache:
        return TickerLookupResult(
            symbol=normalized,
            valid=False,
            error=_not_found_error(normalized, exchanges),
        )

    if exchanges is None:
        from config.settings import get_settings

        exchanges = get_settings().stock_exchange_list()

    pairs = candidate_symbols(normalized, exchanges)
    if not pairs:
        return TickerLookupResult(symbol=normalized, valid=False, error="symbol is required")

    saw_not_found = False
    last_network_error = ""
    for yahoo_symbol, exchange_code in pairs:
        fetched = _fetch_traded_ticker(yahoo_symbol, timeout)
        if fetched.valid:
            result = TickerLookupResult(
                symbol=normalized,
                valid=True,
                exchange=fetched.exchange,
                name=fetched.name,
                resolved_symbol=yahoo_symbol,
                exchange_code=exchange_code,
                currency=fetched.currency,
            )
            _valid_ticker_cache[normalized] = result
            return result
        if _is_not_found(fetched.error):
            saw_not_found = True
        elif _is_network_error(fetched.error):
            last_network_error = fetched.error

    if last_network_error and not saw_not_found:
        return TickerLookupResult(symbol=normalized, valid=False, error=last_network_error)

    result = TickerLookupResult(
        symbol=normalized,
        valid=False,
        error=_not_found_error(normalized, exchanges),
    )
    _invalid_ticker_cache.add(normalized)
    return result


def _not_found_error(symbol: str, exchanges: list[str] | None) -> str:
    if exchanges:
        codes = ", ".join(exchanges)
        return (
            f"symbol '{symbol}' is not a valid traded ticker on configured "
            f"exchanges ({codes})"
        )
    return f"symbol '{symbol}' is not a valid traded ticker (symbol not found)"


def _is_qualified_symbol(symbol: str) -> bool:
    if any(symbol.endswith(suffix) for suffix in _QUALIFIED_SUFFIXES):
        return True
    return False


def _exchange_code_for_qualified(symbol: str) -> str | None:
    for code, suffix in EXCHANGE_SUFFIXES.items():
        if suffix and symbol.endswith(suffix):
            return code
    return None


def _is_not_found(error: str) -> bool:
    return "not a valid traded ticker" in error


def _is_network_error(error: str) -> bool:
    return "market lookup unavailable" in error


def _fetch_traded_ticker(normalized: str, timeout: float) -> TickerLookupResult:
    try:
        with httpx.Client(timeout=timeout, headers={"User-Agent": _USER_AGENT}) as client:
            response = client.get(
                _YAHOO_CHART_URL.format(symbol=normalized),
                params={"range": "5d", "interval": "1d"},
            )
            if response.status_code == 404:
                return TickerLookupResult(
                    symbol=normalized,
                    valid=False,
                    error=(
                        f"symbol '{normalized}' is not a valid traded ticker (symbol not found)"
                    ),
                )
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        logger.warning("Ticker lookup failed for %s: %s", normalized, exc)
        return TickerLookupResult(
            symbol=normalized,
            valid=False,
            error=f"Could not verify ticker '{normalized}' (market lookup unavailable)",
        )

    chart = payload.get("chart") or {}
    results = chart.get("result")
    if not results:
        description = (chart.get("error") or {}).get("description") or "symbol not found"
        return TickerLookupResult(
            symbol=normalized,
            valid=False,
            error=f"symbol '{normalized}' is not a valid traded ticker ({description})",
        )

    meta = results[0].get("meta") or {}
    exchange = (
        str(meta.get("fullExchangeName") or meta.get("exchangeName") or "").strip()
    )
    name = str(meta.get("shortName") or meta.get("longName") or "").strip()
    yahoo_symbol = str(meta.get("symbol") or normalized).strip().upper()
    currency = _normalize_trading_currency(str(meta.get("currency") or ""))
    return TickerLookupResult(
        symbol=normalized,
        valid=True,
        exchange=exchange,
        name=name,
        resolved_symbol=yahoo_symbol,
        currency=currency,
    )


def _normalize_trading_currency(raw: str) -> str:
    """Return Yahoo ``meta.currency`` with minimal normalization."""
    value = (raw or "").strip()
    if not value:
        return ""
    if value == "GBp":
        return "GBp"
    return value.upper()
