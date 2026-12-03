"""Environment-backed settings for ingestion."""

from pathlib import Path

import httpx
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class IngestSettings(BaseSettings):
    """Runtime configuration; secrets are read from the environment or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="ATLAS_",
        extra="ignore",
    )

    api_base_url: str = "https://mock.atlas"
    api_token: SecretStr | None = None
    api_timeout_seconds: float = Field(default=10.0, gt=0)
    api_retries: int = Field(default=5, ge=0)
    concurrency: int = Field(default=10, ge=1)
    max_reject_rate: float = Field(default=0.1, ge=0, le=1)
    markdown_path: Path = Path("data/kb")
    csv_path: Path = Path("data/tickets.csv")

    @field_validator("api_token", mode="before")
    @classmethod
    def empty_token_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


def create_api_client(settings: IngestSettings) -> httpx.Client:
    """Create a timed API client, unwrapping a token only for its auth header."""
    headers = {"Accept": "application/json"}
    if settings.api_token is not None:
        headers["Authorization"] = f"Bearer {settings.api_token.get_secret_value()}"
    return httpx.Client(
        base_url=settings.api_base_url,
        timeout=settings.api_timeout_seconds,
        headers=headers,
    )
