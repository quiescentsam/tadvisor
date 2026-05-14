"""Environment-driven settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["openai", "ollama"]


def _default_ledger_dir() -> Path:
    """CSV ledger snapshots under ``portfolio/ledger_data/`` (one subdir per portfolio_id)."""
    return Path(__file__).resolve().parents[1] / "portfolio" / "ledger_data"


class Settings(BaseSettings):
    """Runtime configuration loaded from environment and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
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


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
