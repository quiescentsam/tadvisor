"""Environment-driven settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["openai", "ollama"]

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


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()


REPO_ROOT = _REPO_ROOT
