"""Decide entry path: health + ``POST /decide`` (delegates to ``agents.decide``)."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from agents.decide import adecide, adecide_stream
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


@router.post("/decide/stream")
async def decide_stream_endpoint(body: PortfolioRequest) -> StreamingResponse:
    """NDJSON stream: one ``DecideStreamEvent`` per line per completed graph node."""

    async def ndjson_lines() -> AsyncIterator[bytes]:
        pf = PortfolioState.model_validate(body.model_dump())
        try:
            async for event in adecide_stream(pf):
                line = json.dumps(event.model_dump(mode="json")) + "\n"
                yield line.encode("utf-8")
        except Exception as exc:
            logger.exception("decide stream failed")
            err = json.dumps({"stage": "error", "payload": {"detail": str(exc)}}) + "\n"
            yield err.encode("utf-8")

    return StreamingResponse(
        ndjson_lines(),
        media_type="application/x-ndjson",
    )
