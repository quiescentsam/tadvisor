"""Assemble the FastAPI application from routers (thin HTTP layer over agents / portfolio)."""

from __future__ import annotations

import logging

from fastapi import FastAPI

from api.decide import router as decide_router
from api.memory import router as memory_router
from api.portfolio import router as portfolio_router

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")

app = FastAPI(title="TAdvisor Multi-Agent Trading API", version="0.2.0")
app.include_router(decide_router)
app.include_router(memory_router)
app.include_router(portfolio_router)
