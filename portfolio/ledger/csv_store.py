"""CSV persistence for portfolio ledgers (one subdirectory per portfolio_id)."""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, TextIO

from config.settings import get_settings
from schemas.portfolio.config import PortfolioConfigRoot
from schemas.portfolio.status import AgentDecisionRecord, TradeRecord

from portfolio.book import PortfolioLedger

_BOOK_HEADERS = [
    "portfolio_id",
    "portfolio_name",
    "cash",
    "realized_pnl",
    "fees_paid",
    "peak_equity",
    "trade_seq",
]
_POSITION_HEADERS = ["symbol", "quantity", "avg_entry_price", "mark_price", "updated_at"]
_TRADE_HEADERS = ["trade_id", "symbol", "side", "quantity", "price", "fees", "ts", "status"]
_DECISION_HEADERS = [
    "step",
    "symbol",
    "ts",
    "research_json",
    "competitive_json",
    "risk_json",
    "trader_json",
]
_POSITION_HISTORY_HEADERS = [
    "cycle_ts",
    "symbol",
    "quantity",
    "avg_entry_price",
    "mark_price",
    "correlation_id",
    "run_window_id",
]


def _fs_safe_portfolio_id(portfolio_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", portfolio_id).strip("_") or "portfolio"


def ledger_subdir(base_dir: Path, portfolio_id: str) -> Path:
    return Path(base_dir) / _fs_safe_portfolio_id(portfolio_id)


def _replace_atomic(path: Path, write_fn: Callable[[TextIO], None]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        with tmp.open("w", newline="", encoding="utf-8") as f:
            write_fn(f)
        tmp.replace(path)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise


def save_ledger(ledger: PortfolioLedger, base_dir: Path | str) -> None:
    """Write book, positions, trades, active_trades, and agent_decisions CSVs under `base_dir/<portfolio_id>/`."""
    root = ledger_subdir(Path(base_dir), ledger.portfolio_id)

    def write_book(f: TextIO) -> None:
        w = csv.DictWriter(f, fieldnames=_BOOK_HEADERS, extrasaction="ignore")
        w.writeheader()
        w.writerow(
            {
                "portfolio_id": ledger.portfolio_id,
                "portfolio_name": ledger.portfolio_name,
                "cash": ledger.cash,
                "realized_pnl": ledger.realized_pnl,
                "fees_paid": ledger.fees_paid,
                "peak_equity": ledger.peak_equity,
                "trade_seq": ledger._trade_seq,
            },
        )

    _replace_atomic(root / "book.csv", write_book)

    def write_positions(f: TextIO) -> None:
        w = csv.DictWriter(f, fieldnames=_POSITION_HEADERS, extrasaction="ignore")
        w.writeheader()
        for sym, pos in sorted(ledger.positions.items()):
            qty = float(pos.get("quantity") or 0.0)
            ua = pos.get("updated_at")
            if qty == 0.0 and pos.get("avg_entry_price") is None and pos.get("mark_price") is None and not ua:
                continue
            avg = pos.get("avg_entry_price")
            mk = pos.get("mark_price")
            w.writerow(
                {
                    "symbol": sym,
                    "quantity": qty,
                    "avg_entry_price": "" if avg is None else avg,
                    "mark_price": "" if mk is None else mk,
                    "updated_at": ua or "",
                },
            )

    _replace_atomic(root / "positions.csv", write_positions)

    def write_trades(filename: str, rows: list[TradeRecord]) -> None:
        def _w(f: TextIO) -> None:
            w = csv.DictWriter(f, fieldnames=_TRADE_HEADERS, extrasaction="ignore")
            w.writeheader()
            for t in rows:
                w.writerow(t.model_dump(mode="json"))

        _replace_atomic(root / filename, _w)

    write_trades("trades.csv", list(ledger.historical_trades))
    write_trades("active_trades.csv", list(ledger.active_trades))

    def write_decisions(f: TextIO) -> None:
        w = csv.DictWriter(f, fieldnames=_DECISION_HEADERS, extrasaction="ignore")
        w.writeheader()
        for d in ledger.agent_decisions:
            w.writerow(
                {
                    "step": d.step,
                    "symbol": d.symbol,
                    "ts": d.ts,
                    "research_json": json.dumps(d.research, separators=(",", ":")),
                    "competitive_json": json.dumps(d.competitive, separators=(",", ":")),
                    "risk_json": json.dumps(d.risk, separators=(",", ":")),
                    "trader_json": json.dumps(d.trader, separators=(",", ":")),
                },
            )

    _replace_atomic(root / "agent_decisions.csv", write_decisions)


def append_positions_history(
    ledger: PortfolioLedger,
    *,
    symbols: list[str],
    prices: dict[str, float],
    cycle_ts: str,
    correlation_id: str,
    run_window_id: str,
    base_dir: Path | str,
) -> None:
    """Append one row per symbol for this trade-run cycle (audit trail)."""
    root = ledger_subdir(Path(base_dir), ledger.portfolio_id)
    root.mkdir(parents=True, exist_ok=True)
    hist_path = root / "positions_history.csv"
    new_file = not hist_path.is_file() or hist_path.stat().st_size == 0
    with hist_path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=_POSITION_HISTORY_HEADERS, extrasaction="ignore")
        if new_file:
            w.writeheader()
        for sym in symbols:
            pos = ledger.positions.get(sym) or {}
            qty = float(pos.get("quantity") or 0.0)
            avg = pos.get("avg_entry_price")
            mk = prices.get(sym)
            if mk is None:
                mk = prices.get(sym.upper())
            if mk is None:
                mk = pos.get("mark_price")
            w.writerow(
                {
                    "cycle_ts": cycle_ts,
                    "symbol": sym,
                    "quantity": qty,
                    "avg_entry_price": "" if avg is None else avg,
                    "mark_price": "" if mk is None else mk,
                    "correlation_id": correlation_id,
                    "run_window_id": run_window_id,
                },
            )


def append_positions_history_if_enabled(
    ledger: PortfolioLedger,
    *,
    symbols: list[str],
    prices: dict[str, float],
    cycle_ts: str,
    correlation_id: str,
    run_window_id: str,
) -> None:
    if not get_settings().ledger_persist:
        return
    append_positions_history(
        ledger,
        symbols=symbols,
        prices=prices,
        cycle_ts=cycle_ts,
        correlation_id=correlation_id,
        run_window_id=run_window_id,
        base_dir=get_settings().ledger_dir,
    )


def save_ledger_if_enabled(ledger: PortfolioLedger) -> None:
    if not get_settings().ledger_persist:
        return
    save_ledger(ledger, get_settings().ledger_dir)


def _float_cell(raw: str) -> float | None:
    raw = raw.strip()
    if raw == "":
        return None
    return float(raw)


def load_ledger(config: PortfolioConfigRoot, base_dir: Path | str) -> PortfolioLedger | None:
    """
    Restore a ledger from CSV if `book.csv` exists for this portfolio id.
    Returns None if no saved state (caller should use `PortfolioLedger.from_config`).
    """
    pid = config.resolved_portfolio_id()
    root = ledger_subdir(Path(base_dir), pid)
    book_path = root / "book.csv"
    if not book_path.is_file():
        return None

    with book_path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return None
    row = rows[0]
    if row.get("portfolio_id") != pid:
        return None

    cash = float(row["cash"])
    realized_pnl = float(row.get("realized_pnl") or 0.0)
    fees_paid = float(row.get("fees_paid") or 0.0)
    peak_equity = float(row.get("peak_equity") or cash)
    trade_seq = int(row.get("trade_seq") or 0)
    portfolio_name = (row.get("portfolio_name") or "").strip() or config.portfolio_name

    positions: dict[str, dict[str, Any]] = {}
    pos_path = root / "positions.csv"
    if pos_path.is_file():
        with pos_path.open(newline="", encoding="utf-8") as f:
            for pr in csv.DictReader(f):
                sym = pr["symbol"].strip()
                qty = float(pr.get("quantity") or 0.0)
                avg = _float_cell(pr.get("avg_entry_price") or "")
                mk = _float_cell(pr.get("mark_price") or "")
                ua = (pr.get("updated_at") or "").strip() or None
                positions[sym] = {
                    "quantity": qty,
                    "avg_entry_price": avg,
                    "mark_price": mk,
                    **({"updated_at": ua} if ua else {}),
                }

    def read_trades(name: str) -> list[TradeRecord]:
        p = root / name
        if not p.is_file():
            return []
        out: list[TradeRecord] = []
        with p.open(newline="", encoding="utf-8") as f:
            for tr in csv.DictReader(f):
                out.append(TradeRecord.model_validate(tr))
        return out

    historical = read_trades("trades.csv")
    active = read_trades("active_trades.csv")

    decisions: list[AgentDecisionRecord] = []
    dec_path = root / "agent_decisions.csv"
    if dec_path.is_file():
        with dec_path.open(newline="", encoding="utf-8") as f:
            for dr in csv.DictReader(f):
                decisions.append(
                    AgentDecisionRecord(
                        step=int(dr["step"]),
                        symbol=dr["symbol"],
                        ts=dr.get("ts") or "",
                        research=json.loads(dr.get("research_json") or "{}"),
                        competitive=json.loads(dr.get("competitive_json") or "{}"),
                        risk=json.loads(dr.get("risk_json") or "{}"),
                        trader=json.loads(dr.get("trader_json") or "{}"),
                    ),
                )

    return PortfolioLedger(
        portfolio_id=pid,
        portfolio_name=portfolio_name,
        cash=cash,
        positions=positions,
        realized_pnl=realized_pnl,
        fees_paid=fees_paid,
        peak_equity=peak_equity,
        historical_trades=historical,
        active_trades=active,
        agent_decisions=decisions,
        _trade_seq=trade_seq,
    )


def try_load_ledger(config: PortfolioConfigRoot) -> PortfolioLedger | None:
    if not get_settings().ledger_persist:
        return None
    return load_ledger(config, get_settings().ledger_dir)
