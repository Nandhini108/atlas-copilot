"""Append-only persistence for privacy-conscious model-call telemetry."""

import asyncio
from pathlib import Path

from atlas_copilot.api.schemas import SummaryTelemetry


class TelemetryWriter:
    """Write one JSON Lines telemetry record per summarization request."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = asyncio.Lock()

    async def write(self, record: SummaryTelemetry) -> None:
        async with self._lock:
            await asyncio.to_thread(self._append, record.model_dump_json())

    def _append(self, serialized: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as file:
            file.write(serialized)
            file.write("\n")
