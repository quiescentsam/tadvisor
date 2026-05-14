"""Optional Langfuse OpenTelemetry tracing for the trading orchestrator."""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

_ready_logged = False


def _sync_langfuse_env_from_settings() -> None:
    """Ensure Langfuse SDK sees credentials from pydantic-loaded ``.env``."""
    from config.settings import get_settings

    s = get_settings()
    if s.langfuse_public_key:
        os.environ["LANGFUSE_PUBLIC_KEY"] = s.langfuse_public_key.strip()
    if s.langfuse_secret_key:
        os.environ["LANGFUSE_SECRET_KEY"] = s.langfuse_secret_key.strip()
    if s.langfuse_base_url:
        os.environ["LANGFUSE_BASE_URL"] = s.langfuse_base_url.strip().rstrip("/")
    # SDK gate (distinct from tadvisor's LANGFUSE_TRACING).
    os.environ["LANGFUSE_TRACING_ENABLED"] = (
        "true" if s.langfuse_sdk_tracing_enabled else "false"
    )


def get_langfuse_client() -> Any | None:
    """
    Return the Langfuse singleton client, or ``None`` if tracing is disabled,
    credentials are missing, or the ``langfuse`` package is not installed.
    """
    from config.settings import REPO_ROOT, get_settings

    global _ready_logged

    s = get_settings()
    if not s.langfuse_tracing_enabled():
        logger.debug(
            "Langfuse inactive: tadvisor LANGFUSE_TRACING=%s SDK LANGFUSE_TRACING_ENABLED=%s "
            "public_key=%s secret_key=%s env_file=%s",
            s.langfuse_tracing,
            s.langfuse_sdk_tracing_enabled,
            bool((s.langfuse_public_key or "").strip()),
            bool((s.langfuse_secret_key or "").strip()),
            REPO_ROOT / ".env",
        )
        return None
    _sync_langfuse_env_from_settings()
    try:
        from langfuse import get_client

        client = get_client()
        if not _ready_logged:
            base = (s.langfuse_base_url or "").strip() or os.environ.get(
                "LANGFUSE_BASE_URL", "https://cloud.langfuse.com"
            )
            logger.info("Langfuse tracing enabled; exporting spans to %s", base.rstrip("/"))
            _ready_logged = True
        return client
    except ImportError:
        logger.warning("Install langfuse to enable Langfuse tracing (pip install langfuse).")
        return None
    except Exception as exc:  # pragma: no cover - SDK init edge cases
        logger.warning("Langfuse client unavailable: %s", exc)
        return None


def flush_langfuse(client: Any | None) -> None:
    if client is None:
        return
    try:
        client.flush()
    except Exception as exc:  # pragma: no cover
        logger.warning("Langfuse flush failed: %s", exc)
