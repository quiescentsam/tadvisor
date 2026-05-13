"""Deterministic performance metrics for tests and comparison."""

from __future__ import annotations

import math
from typing import Sequence


def max_drawdown(equity_curve: Sequence[float]) -> float:
    if not equity_curve:
        return 0.0
    peak = equity_curve[0]
    max_dd = 0.0
    for x in equity_curve:
        peak = max(peak, x)
        if peak > 0:
            max_dd = max(max_dd, 1.0 - x / peak)
    return max_dd


def total_return(equity_curve: Sequence[float]) -> float:
    if len(equity_curve) < 2 or equity_curve[0] <= 0:
        return 0.0
    return equity_curve[-1] / equity_curve[0] - 1.0


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


def _std(xs: list[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = _mean(xs)
    v = sum((x - m) ** 2 for x in xs) / (len(xs) - 1)
    return math.sqrt(v)


def sharpe_ratio(
    equity_curve: Sequence[float],
    periods_per_year: float = 252.0,
    risk_free: float = 0.0,
) -> float:
    if len(equity_curve) < 3:
        return 0.0
    rets: list[float] = []
    for a, b in zip(equity_curve[:-1], equity_curve[1:]):
        if a > 0:
            rets.append(b / a - 1.0 - risk_free / periods_per_year)
    sd = _std(rets)
    if sd <= 1e-12:
        return 0.0
    return (_mean(rets) / sd) * math.sqrt(periods_per_year)


def compare_metrics(rows: dict[str, dict[str, float]], sort_by: str) -> list[tuple[str, float]]:
    out: list[tuple[str, float]] = []
    for pid, m in rows.items():
        out.append((pid, float(m.get(sort_by, 0.0))))
    lower_is_better = sort_by in ("max_drawdown",)
    out.sort(key=lambda x: x[1], reverse=not lower_is_better)
    return out
