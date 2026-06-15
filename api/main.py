"""Assemble the FastAPI application from routers (thin HTTP layer over agents / portfolio)."""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.decide import router as decide_router
from api.memory import router as memory_router
from api.portfolio import router as portfolio_router

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")

app = FastAPI(title="TAdvisor Multi-Agent Trading API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:3000",
        "http://localhost:3000",
        "http://127.0.0.1:3001",
        "http://localhost:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(decide_router)
app.include_router(memory_router)
app.include_router(portfolio_router)
