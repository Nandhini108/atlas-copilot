"""Validated HTTP request and response contracts for the Atlas API."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from atlas_copilot.ingestion.schema import CorpusKind, CorpusSource

type SourceName = CorpusSource
type Severity = Literal["low", "medium", "high", "critical"]
type TicketCategory = Literal["access", "network", "billing", "bug", "other"]
type EntityKind = Literal["person", "product", "system", "customer"]


def _default_sources() -> list[SourceName]:
    return ["markdown", "csv", "api"]


class IngestRequest(BaseModel):
    """Choose which configured sources to ingest."""

    model_config = ConfigDict(extra="forbid")

    sources: list[SourceName] = Field(default_factory=_default_sources, min_length=1)
    api_items: int = Field(
        default=30,
        ge=1,
        le=200,
        description="Maximum number of records requested from the mock API.",
    )


class SourceReport(BaseModel):
    """Outcome for a single source in an ingestion request."""

    source: SourceName
    rows: int = Field(ge=0)
    rejects: int = Field(ge=0)
    error: str | None = None


class IngestReport(BaseModel):
    """Aggregate result returned after an ingestion run."""

    rows: int = Field(ge=0)
    rejects: int = Field(ge=0)
    failures: list[str] = Field(default_factory=list)
    by_source: list[SourceReport] = Field(default_factory=list)


class DocumentOut(BaseModel):
    """Public representation of a normalized corpus record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    source: SourceName
    kind: CorpusKind
    title: str
    text: str
    created_at: datetime | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class Page[T](BaseModel):
    """A page of documents and its pagination metadata."""

    items: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class Health(BaseModel):
    """Health endpoint response."""

    status: Literal["ok"]
    version: str


class SummaryEntity(BaseModel):
    """A named person, product, system, or customer in a support ticket."""

    model_config = ConfigDict(extra="forbid")

    kind: EntityKind
    value: str

    @field_validator("value")
    @classmethod
    def require_nonblank_value(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("entity value must not be blank")
        return value


class TicketSummary(BaseModel):
    """Validated structured summary of a support ticket."""

    model_config = ConfigDict(extra="forbid")

    severity: Severity
    category: TicketCategory
    entities: list[SummaryEntity]
    summary: str

    @field_validator("summary")
    @classmethod
    def require_nonblank_summary(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("summary must not be blank")
        return value


class SummarizeIn(BaseModel):
    """Summarize either a stored ticket/document or supplied text."""

    model_config = ConfigDict(extra="forbid")

    document_id: str | None = Field(default=None, min_length=1, max_length=200)
    text: str | None = Field(default=None, min_length=10, max_length=8000)

    @model_validator(mode="after")
    def exactly_one_input(self) -> "SummarizeIn":
        if (self.document_id is None) == (self.text is None):
            raise ValueError("send exactly one of document_id or text")
        return self


class SummaryTelemetry(BaseModel):
    """Cost and latency metadata; intentionally excludes ticket text and prompts."""

    request_id: UUID
    timestamp: datetime
    model: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    latency_ms: int = Field(ge=0)
    attempts: int = Field(ge=0)
    outcome: Literal[
        "ok",
        "invalid_output",
        "timeout",
        "budget_exceeded",
        "provider_error",
    ]


class SummarizeOut(BaseModel):
    """Structured summary and its per-request telemetry."""

    summary: TicketSummary
    telemetry: SummaryTelemetry
