"""LLM construction, structured output, and retry helpers."""

from __future__ import annotations

import logging
from typing import Any, TypeVar

from langchain_core.runnables import Runnable
from pydantic import BaseModel
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from langchain_core.language_models.chat_models import BaseChatModel

from config.ollama_settings import get_ollama_settings
from config.settings import get_settings

logger = logging.getLogger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)


def build_chat_model() -> BaseChatModel:
    """Create the base chat model from settings (OpenAI or local Ollama)."""
    settings = get_settings()
    if settings.mock_llm:
        raise RuntimeError("build_chat_model() should not be called when MOCK_LLM=true")
    if settings.llm_provider == "ollama":
        from langchain_ollama import ChatOllama

        ollama = get_ollama_settings()
        logger.info(
            "Using Ollama at %s model=%s (from configs/llm/ollama.env or env)",
            ollama.ollama_base_url,
            ollama.ollama_model,
        )
        return ChatOllama(
            base_url=ollama.ollama_base_url,
            model=ollama.ollama_model,
            temperature=0.2,
        )
    from langchain_openai import ChatOpenAI

    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY is required when MOCK_LLM=false and LLM_PROVIDER=openai")
    return ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
        temperature=0.2,
    )


def structured_runnable(schema: type[TModel]) -> Runnable[Any, TModel]:
    """Return chat model bound with `with_structured_output` for `schema`."""
    llm = build_chat_model()
    logger.info("Structured runnable bound for schema=%s", schema.__name__)
    return llm.with_structured_output(schema)


class TransientModelError(Exception):
    """Raised for retryable model failures (timeout, rate limit)."""


def _is_retryable(exc: BaseException) -> bool:
    """Heuristic: retry on common transient OpenAI / HTTP errors."""
    import httpx

    if isinstance(exc, (TimeoutError, httpx.TimeoutException, httpx.TransportError)):
        return True
    name = type(exc).__name__.lower()
    return any(
        token in name
        for token in (
            "ratelimit",
            "rate_limit",
            "serviceunavailable",
            "internalserver",
            "apiconnection",
            "timeout",
        )
    )


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type(TransientModelError),
)
def invoke_with_retry(runnable: Runnable[Any, TModel], payload: dict[str, Any]) -> TModel:
    """Synchronous invoke with retries on transient failures."""
    try:
        return runnable.invoke(payload)
    except Exception as exc:
        if _is_retryable(exc):
            logger.warning("Retryable model error: %s", exc)
            raise TransientModelError(str(exc)) from exc
        raise


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type(TransientModelError),
)
async def ainvoke_with_retry(
    runnable: Runnable[Any, TModel],
    payload: dict[str, Any],
) -> TModel:
    """Async invoke with retries on transient failures."""
    try:
        return await runnable.ainvoke(payload)
    except Exception as exc:
        if _is_retryable(exc):
            logger.warning("Retryable model error (async): %s", exc)
            raise TransientModelError(str(exc)) from exc
        raise
