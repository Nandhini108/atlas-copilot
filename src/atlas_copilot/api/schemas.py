"""Validated HTTP request and response contracts for the Atlas API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from atlas_copilot.ingestion.schema import CorpusKind, CorpusSource

type SourceName = CorpusSource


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
