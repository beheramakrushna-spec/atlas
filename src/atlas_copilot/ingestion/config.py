"""Environment-backed configuration for the Atlas Copilot ingestion pipeline."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class IngestionConfig(BaseSettings):
    """Settings loaded from environment variables (e.g. ATLAS_INGEST_*)."""

    model_config = SettingsConfigDict(
        env_prefix="ATLAS_INGEST_",
        extra="ignore",
    )

    api_base_url: str | None = Field(default=None)
    api_token: str | None = Field(default=None, repr=False)
    request_timeout_seconds: float = Field(default=5.0, gt=0.0)
    max_retries: int = Field(default=3, ge=0, le=10)
    backoff_base_seconds: float = Field(default=0.05, ge=0.0)
    max_pages: int = Field(default=50, ge=1)
    min_corpus_records: int = Field(default=1, ge=0)
