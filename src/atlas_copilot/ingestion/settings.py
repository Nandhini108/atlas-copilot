"""Environment-backed settings for ingestion."""

from pathlib import Path
from typing import Self

import httpx
from pydantic import Field, SecretStr, field_validator, model_validator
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
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_pricing_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    llm_max_attempts: int = Field(default=3, ge=1, le=3)
    llm_max_output_tokens: int = Field(default=400, ge=1, le=2000)
    llm_max_call_cost_usd: float = Field(default=0.05, gt=0)
    llm_budget_cap_usd: float = Field(default=0.5, gt=0)
    llm_input_price_per_million_usd: float = Field(default=0.15, ge=0)
    llm_output_price_per_million_usd: float = Field(default=0.6, ge=0)
    telemetry_path: Path = Path("data/telemetry.jsonl")

    @field_validator("api_token", mode="before")
    @classmethod
    def empty_token_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("llm_api_key", mode="before")
    @classmethod
    def empty_llm_key_is_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("llm_base_url", mode="before")
    @classmethod
    def empty_llm_base_url_is_unset(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def pricing_matches_selected_model(self) -> Self:
        if self.llm_model != self.llm_pricing_model:
            raise ValueError("ATLAS_LLM_PRICING_MODEL must match ATLAS_LLM_MODEL")
        return self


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
