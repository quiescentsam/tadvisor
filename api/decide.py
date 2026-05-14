"""Decide entry path: health + ``POST /decide`` (delegates to ``agents.decide``)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from agents.decide import adecide
from api.schemas import PortfolioRequest
from schemas.agent.outputs import FinalTradingDecision, PortfolioState

logger = logging.getLogger(__name__)

router = APIRouter(tags=["decide"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/decide", response_model=FinalTradingDecision)
async def decide_endpoint(body: PortfolioRequest) -> FinalTradingDecision:
    try:
        pf = PortfolioState.model_validate(body.model_dump())
        return await adecide(pf)
    except Exception as exc:
        logger.exception("decide failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
