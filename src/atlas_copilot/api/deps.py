"""Application settings, shared clients, and service dependencies."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from functools import lru_cache
from random import Random
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Request

from atlas_copilot.api.store import DocumentStore
from atlas_copilot.ingestion.settings import IngestSettings


def _mock_upstream() -> httpx.MockTransport:
    """Provide deterministic mock tickets for the Day 4 sample endpoint."""
    attempts: dict[int, int] = {}
    randomizer = Random(4)

    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.005)
        try:
            ticket_id = int(request.url.path.rsplit("/", 1)[-1])
        except ValueError:
            return httpx.Response(404)

        attempts[ticket_id] = attempts.get(ticket_id, 0) + 1
        if ticket_id == 5 and attempts[ticket_id] == 1:
            return httpx.Response(429, headers={"Retry-After": "0.01"})

        title = "x" if ticket_id == 7 else f"Mock API ticket {ticket_id}"
        return httpx.Response(
            200,
            json={
                "id": ticket_id,
                "title": title,
                "priority": randomizer.choice(("low", "medium", "high")),
                "created_at": datetime.now(UTC).isoformat(),
            },
        )

    return httpx.MockTransport(handler)


@lru_cache
def get_settings() -> IngestSettings:
    """Return cached process settings loaded from environment and .env."""
    return IngestSettings()


def get_store(request: Request) -> DocumentStore:
    """Get this application's in-memory document store."""
    store = request.app.state.store
    if not isinstance(store, DocumentStore):
        raise RuntimeError("application document store is not initialized")
    return store


def get_http(request: Request) -> httpx.AsyncClient:
    """Get the pooled async HTTP client created for this application."""
    client = request.app.state.http
    if not isinstance(client, httpx.AsyncClient):
        raise RuntimeError("application HTTP client is not initialized")
    return client


def get_ingest_semaphore(request: Request) -> asyncio.Semaphore:
    """Get the application-wide cap for concurrent ingestion runs."""
    semaphore = request.app.state.ingest_semaphore
    if not isinstance(semaphore, asyncio.Semaphore):
        raise RuntimeError("application ingestion semaphore is not initialized")
    return semaphore


def get_upstream_semaphore(request: Request) -> asyncio.Semaphore:
    """Get the application-wide cap for concurrent upstream API calls."""
    semaphore = request.app.state.upstream_semaphore
    if not isinstance(semaphore, asyncio.Semaphore):
        raise RuntimeError("application upstream semaphore is not initialized")
    return semaphore


StoreDep = Annotated[DocumentStore, Depends(get_store)]
HttpDep = Annotated[httpx.AsyncClient, Depends(get_http)]
SemaphoreDep = Annotated[asyncio.Semaphore, Depends(get_ingest_semaphore)]
UpstreamSemaphoreDep = Annotated[
    asyncio.Semaphore,
    Depends(get_upstream_semaphore),
]
SettingsDep = Annotated[IngestSettings, Depends(get_settings)]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Create shared resources once and close network resources at shutdown."""
    settings = get_settings()
    app.state.settings = settings
    limits = httpx.Limits(
        max_connections=settings.concurrency,
        max_keepalive_connections=settings.concurrency,
    )
    mock_transport = (
        _mock_upstream()
        if settings.api_base_url.endswith((".example", "mock.atlas"))
        else None
    )
    app.state.http = httpx.AsyncClient(
        base_url=settings.api_base_url,
        timeout=settings.api_timeout_seconds,
        limits=limits,
        headers={"Accept": "application/json"},
        transport=mock_transport,
    )
    app.state.store = DocumentStore()
    app.state.ingest_semaphore = asyncio.Semaphore(settings.concurrency)
    app.state.upstream_semaphore = asyncio.Semaphore(settings.concurrency)
    try:
        yield
    finally:
        await app.state.http.aclose()
