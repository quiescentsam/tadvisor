"""Optional FastAPI layer for the orchestrator and portfolio testing."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from orchestrator.trading_orchestrator import TradingOrchestrator
from portfolio.loader import load_portfolio_config
from portfolio.metrics import compare_metrics, max_drawdown, sharpe_ratio, total_return
from portfolio.runtime import default_registry
from schemas.agent_outputs import FinalTradingDecision, PortfolioState
from schemas.portfolio_config import PortfolioConfigRoot
from schemas.portfolio_status import PortfolioStatus

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="TAdvisor Multi-Agent Trading API", version="0.2.0")
_orch = TradingOrchestrator()


class PortfolioRequest(BaseModel):
    """Request body mirroring `PortfolioState` fields."""

    equity: float = Field(gt=0)
    cash: float = Field(ge=0)
    symbol: str
    position_quantity: float = 0.0
    avg_entry_price: float | None = None
    max_position_fraction: float = Field(default=0.2, ge=0.0, le=1.0)
    risk_budget_fraction: float = Field(default=0.05, ge=0.0, le=1.0)


class LoadPortfolioRequest(BaseModel):
    yaml_path: str = Field(description="Absolute or workspace-relative path to portfolio YAML.")


class PricesBody(BaseModel):
    prices: dict[str, float] = Field(default_factory=dict)
    reset: bool = False


class ComparePortfoliosBody(BaseModel):
    portfolio_ids: list[str]
    prices: dict[str, float] = Field(default_factory=dict)
    metric: str = "max_drawdown"


def _prices_for_config(config: PortfolioConfigRoot, prices: dict[str, float]) -> dict[str, float]:
    out = {str(k).upper(): float(v) for k, v in prices.items()}
    for s in config.list_of_assets:
        out.setdefault(str(s).upper(), 100.0)
    return out


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/decide", response_model=FinalTradingDecision)
async def decide(body: PortfolioRequest) -> FinalTradingDecision:
    try:
        pf = PortfolioState.model_validate(body.model_dump())
        return await _orch.arun(pf)
    except Exception as exc:
        logger.exception("decide failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/memory/snapshot")
async def memory_snapshot() -> dict[str, Any]:
    from memory.store import InMemoryStore, get_memory_store

    store = get_memory_store()
    if isinstance(store, InMemoryStore):
        return store.snapshot()
    return {"detail": "Snapshot only implemented for InMemoryStore"}


@app.get("/portfolios")
async def list_portfolios() -> dict[str, list[str]]:
    return {"portfolio_ids": default_registry.list_ids()}


@app.post("/portfolios/load")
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


@app.post("/portfolios/{portfolio_id}/simulate")
async def portfolios_simulate(portfolio_id: str, body: PricesBody) -> dict[str, Any]:
    try:
        ent = default_registry.get(portfolio_id)
        cfg = ent["config"]
        assert isinstance(cfg, PortfolioConfigRoot)
        prices = _prices_for_config(cfg, body.prices)
        res = default_registry.run_simulation(portfolio_id, prices, reset=body.reset)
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


@app.post("/portfolios/{portfolio_id}/status", response_model=PortfolioStatus)
async def portfolio_status(portfolio_id: str, body: PricesBody) -> PortfolioStatus:
    try:
        ent = default_registry.get(portfolio_id)
        cfg = ent["config"]
        assert isinstance(cfg, PortfolioConfigRoot)
        prices = _prices_for_config(cfg, body.prices)
        return default_registry.status(portfolio_id, prices)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown portfolio_id") from exc


@app.post("/portfolios/compare")
async def portfolios_compare(body: ComparePortfoliosBody) -> dict[str, Any]:
    rows: dict[str, dict[str, float]] = {}
    try:
        for pid in body.portfolio_ids:
            ent = default_registry.get(pid)
            cfg = ent["config"]
            assert isinstance(cfg, PortfolioConfigRoot)
            prices = _prices_for_config(cfg, body.prices)
            res = default_registry.run_simulation(pid, prices, reset=True)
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


@app.get("/portfolios/{portfolio_id}/memory")
async def portfolio_memory(portfolio_id: str) -> dict[str, Any]:
    try:
        return default_registry.memory_snapshot(portfolio_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown portfolio_id") from exc
