"""Health check endpoint."""

from fastapi import APIRouter

from atlas_copilot import __version__
from atlas_copilot.api.schemas import Health

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health, summary="Check service health")
async def health() -> Health:
    """Report that the API process is responsive."""
    return Health(status="ok", version=__version__)
