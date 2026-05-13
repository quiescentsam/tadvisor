"""Ollama-only settings loaded from `configs/llm/ollama.env` (and process env)."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[1]
OLLAMA_ENV_FILE = _REPO_ROOT / "configs" / "llm" / "ollama.env"


class OllamaSettings(BaseSettings):
    """Local Ollama endpoint and model — keep keys out of the root `.env`."""

    model_config = SettingsConfigDict(
        env_file=str(OLLAMA_ENV_FILE) if OLLAMA_ENV_FILE.is_file() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ollama_base_url: str = Field(
        default="http://127.0.0.1:11434",
        alias="OLLAMA_BASE_URL",
    )
    ollama_model: str = Field(default="llama3.2", alias="OLLAMA_MODEL")


@lru_cache
def get_ollama_settings() -> OllamaSettings:
    return OllamaSettings()
