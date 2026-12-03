"""FastAPI application entry point."""

from fastapi import FastAPI

from atlas_copilot import __version__
from atlas_copilot.api.deps import lifespan
from atlas_copilot.api.routes.documents import router as documents_router
from atlas_copilot.api.routes.health import router as health_router
from atlas_copilot.api.routes.ingest import router as ingest_router
from atlas_copilot.api.routes.summarize import router as summarize_router

app = FastAPI(
    title="Atlas Copilot API",
    version=__version__,
    description=(
        "Async service for Atlas Copilot ingestion, documents, and structured "
        "ticket summaries."
    ),
    lifespan=lifespan,
)
app.include_router(health_router)
app.include_router(ingest_router)
app.include_router(documents_router)
app.include_router(summarize_router)
