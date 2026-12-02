"""Runtime settings, loaded from environment variables and an optional ``.env`` file.

Secrets (the Gemini API key) are only ever read from the environment; they have no
default and are never logged.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal["mock", "gemini"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class Settings(BaseSettings):
    """Application settings.

    Every field can be overridden by an environment variable of the same name
    (case-insensitive), e.g. ``LLM_PROVIDER=gemini``.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    llm_provider: LLMProvider = "mock"
    gemini_api_key: SecretStr | None = None

    data_dir: Path = Path("data")
    qdrant_path: Path = Path("data") / "qdrant"

    seed: int = Field(default=42, ge=0)
    log_level: LogLevel = "INFO"

    @model_validator(mode="after")
    def _require_key_for_gemini(self) -> Self:
        if self.llm_provider == "gemini" and self.gemini_api_key is None:
            msg = "LLM_PROVIDER=gemini requires GEMINI_API_KEY to be set (see .env.example)."
            raise ValueError(msg)
        return self

    @property
    def raw_dir(self) -> Path:
        """Directory holding downloaded source files (gitignored)."""
        return self.data_dir / "raw"

    @property
    def processed_dir(self) -> Path:
        """Directory holding extracted text and chunks."""
        return self.data_dir / "processed"

    @property
    def manifest_path(self) -> Path:
        """Path to the source manifest."""
        return self.data_dir / "manifest.yaml"
