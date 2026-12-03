"""End-to-end ingestion and corpus publication."""

import json
import logging
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from atlas_copilot.ingestion.quality import enforce_reject_rate, quality_report
from atlas_copilot.ingestion.schema import (
    CorpusRecord,
    CorpusSource,
    CsvTicketInput,
    SourceIssue,
    TicketInput,
)
from atlas_copilot.ingestion.settings import IngestSettings
from atlas_copilot.ingestion.sources import ApiSource, RawRecord, Source
from atlas_copilot.models import Document, Ticket
from atlas_copilot.models.ticket import Status

logger = logging.getLogger(__name__)


def _as_record(source: CorpusSource, raw: dict[str, Any]) -> CorpusRecord:
    if source == "markdown":
        record = CorpusRecord(
            source="markdown",
            kind="document",
            **raw,
        )
        Document(
            id=record.id,
            title=record.title,
            text=record.text,
            source="markdown",
        )
        return record

    model = CsvTicketInput if source == "csv" else TicketInput
    data = model.model_validate(raw)
    status: Status = "closed" if data.closed_at is not None else "open"
    domain_ticket = (
        Ticket(
            id=data.id,
            title=data.title,
            priority=data.priority,
            status=status,
            tags=data.tags,
            created_at=data.created_at,
        )
        if data.created_at is not None
        else Ticket(
            id=data.id,
            title=data.title,
            priority=data.priority,
            status=status,
            tags=data.tags,
        )
    )
    return CorpusRecord(
        id=f"ticket:{domain_ticket.id}",
        source=source,
        kind="ticket",
        title=domain_ticket.title,
        text=domain_ticket.title,
        created_at=data.created_at,
        metadata={
            "priority": domain_ticket.priority,
            "category": data.category,
            "status": domain_ticket.status,
            "tags": "; ".join(domain_ticket.tags),
        },
    )


def _reject(
    source: str,
    raw: RawRecord,
) -> dict[str, object]:
    if isinstance(raw, SourceIssue):
        return {
            "source": raw.source,
            "id": raw.record_id,
            "errors": [{"loc": "", "type": raw.message}],
        }
    return {
        "source": source,
        "id": str(raw.get("id", "")) or None,
        "errors": [],
    }


def run(
    sources: list[Source],
    out: Path,
    *,
    settings: IngestSettings | None = None,
) -> dict[str, object]:
    """Load sources, reject malformed rows, quality-check, and publish JSONL."""
    config = settings or IngestSettings()
    accepted: list[CorpusRecord] = []
    rejected: list[dict[str, object]] = []
    failed_pages: dict[str, int] = {}
    retries: dict[str, int] = {}
    fetched = 0

    for source in sources:
        source_count = 0
        for raw in source.load():
            fetched += 1
            source_count += 1
            try:
                if isinstance(raw, SourceIssue):
                    raise ValueError(raw.message)
                accepted.append(_as_record(source.name, raw))
            except (ValidationError, ValueError) as error:
                issue = _reject(source.name, raw)
                if isinstance(error, ValidationError):
                    issue["errors"] = [
                        {
                            "loc": ".".join(str(part) for part in item["loc"]),
                            "type": item["type"],
                        }
                        for item in error.errors(include_input=False)
                    ]
                logger.warning(
                    "Rejecting %s record %s",
                    source.name,
                    issue["id"] or "(unknown id)",
                )
                rejected.append(issue)

        if isinstance(source, ApiSource):
            retries[source.name] = source.result.retries
            if source.result.failed_page is not None:
                failed_pages[source.name] = source.result.failed_page

    duplicate_ids = len(accepted) - len({record.id for record in accepted})
    deduplicated = list({record.id: record for record in accepted}.values())
    report = quality_report(
        deduplicated,
        rejected=len(rejected),
        duplicate_ids=duplicate_ids,
        failed_pages=failed_pages,
        retries=retries,
    )
    reject_rate = len(rejected) / fetched if fetched else 0.0
    publishable = (
        bool(deduplicated)
        and not failed_pages
        and reject_rate <= config.max_reject_rate
    )
    report["publishable"] = publishable

    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    (out / "rejects.jsonl").write_text(
        "".join(json.dumps(item, sort_keys=True) + "\n" for item in rejected),
        encoding="utf-8",
    )

    corpus_path = out / "corpus.jsonl"
    if not publishable:
        corpus_path.unlink(missing_ok=True)
    enforce_reject_rate(
        report,
        rejected=len(rejected),
        max_reject_rate=config.max_reject_rate,
        fetched=fetched,
    )
    if failed_pages:
        logger.error("Ingest incomplete; API failed at pages %s", failed_pages)
        return report

    corpus_path.write_text(
        "".join(
            json.dumps(record.model_dump(mode="json"), sort_keys=True) + "\n"
            for record in deduplicated
        ),
        encoding="utf-8",
    )
    return report
