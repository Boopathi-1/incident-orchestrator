"""Application configuration loaded from environment variables."""

import os
from functools import lru_cache
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for IncidentOrchestrator."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-2.5-flash"
    orchestrator_mode: Literal["auto", "live", "mock"] = "auto"
    database_path: str = (
        "/tmp/incidents.db" if os.environ.get("VERCEL") else "./data/incidents.db"
    )
    max_orchestration_steps: int = 8
    tool_timeout_seconds: float = 10.0


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
