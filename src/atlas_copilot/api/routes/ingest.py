"""Asynchronous ingestion endpoint."""

import asyncio
import logging
import random
from dataclasses import dataclass

import httpx
from fastapi import APIRouter, HTTPException, status
from pydantic import ValidationError

from atlas_copilot.api.deps import (
    HttpDep,
    SemaphoreDep,
    SettingsDep,
    StoreDep,
    UpstreamSemaphoreDep,
)
from atlas_copilot.api.schemas import (
    IngestReport,
    IngestRequest,
    SourceName,
    SourceReport,
)
from atlas_copilot.ingestion.http import RETRYABLE_STATUSES, IngestError
from atlas_copilot.ingestion.pipeline import _as_record
from atlas_copilot.ingestion.schema import ApiTicketInput, CorpusRecord
from atlas_copilot.ingestion.settings import IngestSettings
from atlas_copilot.ingestion.sources import CsvSource, MarkdownSource, RawRecord

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ingest", tags=["ingest"])


@dataclass(frozen=True, slots=True)
class _SourceOutcome:
    report: SourceReport
    records: list[CorpusRecord]


async def _get_with_retry(
    client: httpx.AsyncClient,
    path: str,
    *,
    tries: int,
    semaphore: asyncio.Semaphore,
) -> httpx.Response:
    for attempt in range(tries):
        response: httpx.Response | None = None
        try:
            async with semaphore:
                response = await client.get(path)
        except httpx.TransportError:
            if attempt == tries - 1:
                raise IngestError("upstream request failed after retries") from None

        if response is not None and response.status_code not in RETRYABLE_STATUSES:
            response.raise_for_status()
            return response

        if attempt < tries - 1:
            retry_after = response.headers.get("Retry-After") if response else None
            try:
                delay = min(max(float(retry_after), 0.0), 30.0) if retry_after else None
            except ValueError:
                delay = None
            if delay is None:
                delay = random.uniform(0.0, min(30.0, 0.2 * (2**attempt)))
            await asyncio.sleep(delay)

    raise IngestError("upstream request failed after retries")


async def _load_file_records(
    source: SourceName,
    settings: IngestSettings,
) -> list[RawRecord]:
    loader = (
        MarkdownSource(settings.markdown_path)
        if source == "markdown"
        else CsvSource(settings.csv_path)
    )
    return await asyncio.to_thread(lambda: list(loader.load()))


async def _load_api_records(
    client: httpx.AsyncClient,
    *,
    count: int,
    tries: int,
    semaphore: asyncio.Semaphore,
) -> tuple[list[CorpusRecord], int, list[str]]:
    async def fetch_one(item_id: int) -> tuple[int, object]:
        try:
            response = await _get_with_retry(
                client,
                f"/items/{item_id}",
                tries=tries,
                semaphore=semaphore,
            )
            return item_id, response.json()
        except IngestError:
            return item_id, IngestError("upstream retries exhausted")

    outcomes = await asyncio.gather(
        *(fetch_one(item_id) for item_id in range(1, count + 1))
    )
    records: list[CorpusRecord] = []
    rejects = 0
    failures: list[str] = []
    for item_id, raw in outcomes:
        if isinstance(raw, IngestError):
            rejects += 1
            failures.append(f"item {item_id}: upstream retries exhausted")
            continue
        if not isinstance(raw, dict):
            rejects += 1
            continue
        try:
            validated = ApiTicketInput.model_validate(raw)
            records.append(_as_record("api", validated.model_dump()))
        except ValidationError:
            rejects += 1
    return records, rejects, failures


async def _load_one_source(
    source: SourceName,
    *,
    request: IngestRequest,
    client: httpx.AsyncClient,
    settings: IngestSettings,
    upstream_semaphore: asyncio.Semaphore,
) -> _SourceOutcome:
    if source == "api":
        api_records, rejects, failures = await _load_api_records(
            client,
            count=request.api_items,
            tries=settings.api_retries + 1,
            semaphore=upstream_semaphore,
        )
        return _SourceOutcome(
            report=SourceReport(
                source=source,
                rows=len(api_records),
                rejects=rejects,
                error="; ".join(failures) if failures else None,
            ),
            records=api_records,
        )

    raw_records = await _load_file_records(source, settings)
    file_records: list[CorpusRecord] = []
    rejects = 0
    for raw in raw_records:
        try:
            if not isinstance(raw, dict):
                raise ValueError("source entry is malformed")
            file_records.append(_as_record(source, raw))
        except (ValidationError, ValueError):
            rejects += 1
    return _SourceOutcome(
        report=SourceReport(source=source, rows=len(file_records), rejects=rejects),
        records=file_records,
    )


@router.post(
    "",
    response_model=IngestReport,
    responses={
        422: {"description": "Invalid ingestion request"},
        502: {"description": "Every requested source failed"},
    },
    summary="Ingest configured sources",
)
async def ingest(
    body: IngestRequest,
    client: HttpDep,
    settings: SettingsDep,
    store: StoreDep,
    ingest_semaphore: SemaphoreDep,
    upstream_semaphore: UpstreamSemaphoreDep,
) -> IngestReport:
    """Load selected sources concurrently and upsert validated records."""
    async with ingest_semaphore:
        outcomes = await asyncio.gather(
            *(
                _load_one_source(
                    source,
                    request=body,
                    client=client,
                    settings=settings,
                    upstream_semaphore=upstream_semaphore,
                )
                for source in body.sources
            ),
            return_exceptions=True,
        )

    reports: list[SourceReport] = []
    failures: list[str] = []
    records: list[CorpusRecord] = []
    for source, outcome in zip(body.sources, outcomes, strict=True):
        if isinstance(outcome, BaseException):
            if isinstance(outcome, asyncio.CancelledError):
                raise outcome
            logger.error(
                "Ingestion source %s failed with %s",
                source,
                type(outcome).__name__,
            )
            reports.append(
                SourceReport(
                    source=source,
                    rows=0,
                    rejects=0,
                    error="Source unavailable; check server logs.",
                )
            )
            continue
        reports.append(outcome.report)
        records.extend(outcome.records)

    for source, report in zip(body.sources, reports, strict=True):
        if report.error:
            reason = (
                "source unavailable"
                if report.error == "Source unavailable; check server logs."
                else report.error
            )
            failures.append(f"{source}: {reason}")

    total_rows = len(records)
    total_rejects = sum(report.rejects for report in reports)
    if total_rows == 0:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="No records were loaded from the requested sources.",
        )

    store.upsert(records)
    return IngestReport(
        rows=total_rows,
        rejects=total_rejects,
        failures=failures,
        by_source=reports,
    )
