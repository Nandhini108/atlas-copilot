"""Validation schemas for records crossing ingestion boundaries."""

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from atlas_copilot.models.ticket import Priority

type CorpusSource = Literal["markdown", "csv", "api"]
type CorpusKind = Literal["document", "ticket"]


class CorpusRecord(BaseModel):
    """The normalized record shape consumed by downstream Atlas services."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    id: str = Field(min_length=1)
    source: CorpusSource
    kind: CorpusKind
    title: str = Field(min_length=3, max_length=200)
    text: str = Field(min_length=1)
    created_at: datetime | None = None
    metadata: dict[str, str] = Field(default_factory=dict)

    @field_validator("created_at")
    @classmethod
    def normalize_created_at_timezone(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)


class TicketInput(BaseModel):
    """Pydantic boundary model for CSV and API ticket records."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=200)
    priority: Priority = "medium"
    category: str = ""
    created_at: datetime | None = None
    closed_at: datetime | None = None
    tags: tuple[str, ...] = ()

    @field_validator("priority", mode="before")
    @classmethod
    def normalize_priority(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip().lower()
        return {
            "hi": "high",
            "urgent": "high",
            "med": "medium",
            "lo": "low",
        }.get(normalized, normalized)

    @field_validator("created_at", "closed_at", mode="before")
    @classmethod
    def parse_dates(cls, value: object) -> object:
        if value is None or value == "":
            return None
        if not isinstance(value, str):
            return value

        value = value.strip()
        if not value:
            return None
        for date_format in ("%Y/%m/%d %H:%M",):
            try:
                return datetime.strptime(value, date_format)
            except ValueError:
                continue
        return value

    @field_validator("created_at", "closed_at")
    @classmethod
    def normalize_timezone(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @field_validator("tags", mode="before")
    @classmethod
    def normalize_tags(cls, value: object) -> object:
        if isinstance(value, str):
            return tuple(tag.strip() for tag in value.split(";") if tag.strip())
        if isinstance(value, list):
            return tuple(value)
        return value

    @model_validator(mode="after")
    def closed_after_created(self) -> "TicketInput":
        if (
            self.created_at is not None
            and self.closed_at is not None
            and self.closed_at < self.created_at
        ):
            raise ValueError("closed_at is before created_at")
        return self


class CsvTicketInput(TicketInput):
    """CSV tickets require a usable creation date."""

    created_at: datetime


class ApiTicketInput(TicketInput):
    """Mock REST API tickets require a creation timestamp."""

    created_at: datetime


class SourceIssue(BaseModel):
    """A malformed source entry that should be reported without ending the run."""

    source: CorpusSource
    record_id: str | None
    message: str
