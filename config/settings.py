"""Environment-driven settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["openai", "ollama"]
WebSearchProvider = Literal["duckduckgo", "tavily", "serper"]

_REPO_ROOT = Path(__file__).resolve().parents[1]
_ROOT_ENV = _REPO_ROOT / ".env"


def _default_ledger_dir() -> Path:
    """CSV ledger snapshots under ``portfolio/ledger_data/`` (one subdir per portfolio_id)."""
    return _REPO_ROOT / "portfolio" / "ledger_data"


def _strip_optional_outer_quotes(value: object) -> object:
    if not isinstance(value, str):
        return value
    s = value.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        return s[1:-1]
    return s


class Settings(BaseSettings):
    """Runtime configuration loaded from environment and the repo-root ``.env``."""

    model_config = SettingsConfigDict(
        # Always load the tadvisor repo ``.env`` so CLI works from any working directory.
        env_file=_ROOT_ENV,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_model: str = Field(default="gpt-4o-mini", alias="OPENAI_MODEL")
    llm_provider: LLMProvider = Field(default="openai", alias="LLM_PROVIDER")
    mock_llm: bool = Field(default=True, alias="MOCK_LLM")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        alias="LOG_LEVEL",
    )
    redis_url: str | None = Field(default=None, alias="REDIS_URL")
    ledger_dir: Path = Field(default_factory=_default_ledger_dir, alias="LEDGER_DIR")
    ledger_persist: bool = Field(default=True, alias="LEDGER_PERSIST")
    langfuse_public_key: str | None = Field(default=None, alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: str | None = Field(default=None, alias="LANGFUSE_SECRET_KEY")
    langfuse_base_url: str | None = Field(default=None, alias="LANGFUSE_BASE_URL")
    langfuse_tracing: bool = Field(default=True, alias="LANGFUSE_TRACING")
    # Langfuse Python SDK reads this name (not LANGFUSE_TRACING).
    langfuse_sdk_tracing_enabled: bool = Field(default=True, alias="LANGFUSE_TRACING_ENABLED")
    prompt_version: str = Field(default="v1", alias="PROMPT_VERSION")
    coordinator_prompt_version: str | None = Field(
        default=None,
        alias="COORDINATOR_PROMPT_VERSION",
    )
    prompt_source: Literal["file", "langfuse", "auto"] = Field(
        default="file",
        alias="PROMPT_SOURCE",
    )
    prompt_langfuse_label: str = Field(default="production", alias="PROMPT_LANGFUSE_LABEL")
    ticker_validate_traded: bool = Field(default=True, alias="TICKER_VALIDATE_TRADED")
    ticker_lookup_timeout: float = Field(default=5.0, alias="TICKER_LOOKUP_TIMEOUT")
    stock_exchanges: str = Field(
        default="US,UK,DE,JP,HK,FR,NL,CH,AU,CA,IN",
        alias="STOCK_EXCHANGES",
    )
    web_search_enabled: bool = Field(default=True, alias="WEB_SEARCH_ENABLED")
    web_search_provider: WebSearchProvider = Field(
        default="duckduckgo",
        alias="WEB_SEARCH_PROVIDER",
    )
    web_search_max_results: int = Field(default=5, alias="WEB_SEARCH_MAX_RESULTS")
    web_search_timeout: float = Field(default=10.0, alias="WEB_SEARCH_TIMEOUT")
    tavily_api_key: str | None = Field(default=None, alias="TAVILY_API_KEY")
    serper_api_key: str | None = Field(default=None, alias="SERPER_API_KEY")
    maverick_mcp_enabled: bool = Field(default=True, alias="MAVERICK_MCP_ENABLED")
    maverick_mcp_url: str = Field(
        default="http://localhost:8003/mcp",
        alias="MAVERICK_MCP_URL",
    )
    maverick_mcp_timeout: float = Field(default=60.0, alias="MAVERICK_MCP_TIMEOUT")

    @field_validator("web_search_provider", mode="before")
    @classmethod
    def _normalize_web_search_provider(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator(
        "langfuse_public_key",
        "langfuse_secret_key",
        "langfuse_base_url",
        mode="before",
    )
    @classmethod
    def _strip_langfuse_strings(cls, value: object) -> object:
        return _strip_optional_outer_quotes(value)

    def langfuse_tracing_enabled(self) -> bool:
        """True when tracing is on and Langfuse API keys are configured."""
        if not self.langfuse_tracing:
            return False
        if not self.langfuse_sdk_tracing_enabled:
            return False
        pk = (self.langfuse_public_key or "").strip()
        sk = (self.langfuse_secret_key or "").strip()
        return bool(pk and sk)

    def ticker_validation_enabled(self) -> bool:
        """Live traded-ticker checks (skipped in mock LLM mode unless forced on)."""
        if not self.ticker_validate_traded:
            return False
        if self.mock_llm:
            return False
        return True

    def stock_exchange_list(self) -> list[str]:
        """Ordered exchange codes from ``STOCK_EXCHANGES`` (see ``tools.ticker_lookup``)."""
        from tools.ticker_lookup import parse_stock_exchanges

        return parse_stock_exchanges(self.stock_exchanges)


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()


REPO_ROOT = _REPO_ROOT
