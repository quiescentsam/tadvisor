"""CLI helpers (price string parsing for portfolio commands)."""

from __future__ import annotations


def parse_prices(spec: str | None, symbols: list[str]) -> dict[str, float]:
    out: dict[str, float] = {}
    if spec:
        for part in spec.split(","):
            part = part.strip()
            if not part or ":" not in part:
                continue
            sym, px = part.split(":", 1)
            out[sym.strip().upper()] = float(px.strip())
    for s in symbols:
        out.setdefault(s.upper(), 100.0)
    return out
