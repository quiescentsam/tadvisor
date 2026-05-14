"""Process memory snapshot (optional in-process store)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

router = APIRouter(tags=["memory"])


@router.get("/memory/snapshot")
async def memory_snapshot() -> dict[str, Any]:
    from agents.memory.store import InMemoryStore, get_memory_store

    store = get_memory_store()
    if isinstance(store, InMemoryStore):
        return store.snapshot()
    return {"detail": "Snapshot only implemented for InMemoryStore"}
