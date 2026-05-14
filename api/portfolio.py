"""Portfolio registry HTTP surface (load, simulate, status, compare, per-portfolio memory)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException

from api.schemas import ComparePortfoliosBody, LoadPortfolioRequest, PricesBody
from api.utils import prices_for_config
from portfolio.loader import load_portfolio_config
from portfolio.metrics import compare_metrics, max_drawdown, sharpe_ratio, total_return
from portfolio.runtime import default_registry
from schemas.portfolio.config import PortfolioConfigRoot
from schemas.portfolio.status import PortfolioStatus

logger = logging.getLogger(__name__)

router = APIRouter(tags=["portfolios"])


@router.get("/portfolios")
async def list_portfolios() -> dict[str, list[str]]:
    return {"portfolio_ids": default_registry.list_ids()}


@router.post("/portfolios/load")
async def portfolios_load(body: LoadPortfolioRequest) -> dict[str, str]:
    path = Path(body.yaml_path).expanduser()
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"YAML not found: {path}")
    try:
        cfg = load_portfolio_config(path)
        pid = default_registry.register(cfg)
    except Exception as exc:
        logger.exception("load portfolio failed")
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"portfolio_id": pid, "portfolio_name": cfg.portfolio_name}


@router.post("/portfolios/{portfolio_id}/simulate")
async def portfolios_simulate(portfolio_id: str, body: PricesBody) -> dict[str, Any]:
    try:
        ent = default_registry.get(portfolio_id)
        cfg = ent["config"]
        assert isinstance(cfg, PortfolioConfigRoot)
        px = prices_for_config(cfg, body.prices)
        res = default_registry.run_simulation(portfolio_id, px, reset=body.reset)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown portfolio_id") from exc
    except Exception as exc:
        logger.exception("simulate failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    metrics = {
        "max_drawdown": max_drawdown(res.equity_curve),
        "total_return": total_return(res.equity_curve),
        "sharpe": sharpe_ratio(res.equity_curve),
        "final_equity": res.equity_curve[-1] if res.equity_curve else 0.0,
    }
    return {"portfolio_id": res.portfolio_id, "metrics": metrics, "steps": len(res.steps)}


@router.post("/portfolios/{portfolio_id}/status", response_model=PortfolioStatus)
async def portfolio_status(portfolio_id: str, body: PricesBody) -> PortfolioStatus:
    try:
        ent = default_registry.get(portfolio_id)
        cfg = ent["config"]
        assert isinstance(cfg, PortfolioConfigRoot)
        px = prices_for_config(cfg, body.prices)
        return default_registry.status(portfolio_id, px)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown portfolio_id") from exc


@router.post("/portfolios/compare")
async def portfolios_compare(body: ComparePortfoliosBody) -> dict[str, Any]:
    rows: dict[str, dict[str, float]] = {}
    try:
        for pid in body.portfolio_ids:
            ent = default_registry.get(pid)
            cfg = ent["config"]
            assert isinstance(cfg, PortfolioConfigRoot)
            px = prices_for_config(cfg, body.prices)
            res = default_registry.run_simulation(pid, px, reset=True)
            rows[pid] = {
                "max_drawdown": max_drawdown(res.equity_curve),
                "total_return": total_return(res.equity_curve),
                "sharpe": sharpe_ratio(res.equity_curve),
                "final_equity": res.equity_curve[-1] if res.equity_curve else 0.0,
            }
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown portfolio_id: {exc}") from exc
    ranked = compare_metrics(rows, body.metric)
    return {"metric": body.metric, "ranking": ranked, "rows": rows}


@router.get("/portfolios/{portfolio_id}/memory")
async def portfolio_memory(portfolio_id: str) -> dict[str, Any]:
    try:
        return default_registry.memory_snapshot(portfolio_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown portfolio_id") from exc
