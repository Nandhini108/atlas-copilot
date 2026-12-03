"""Corpus quality reporting and publish gate."""

from collections import Counter
from datetime import UTC, datetime

from atlas_copilot.ingestion.http import IngestError
from atlas_copilot.ingestion.schema import CorpusRecord


def quality_report(
    records: list[CorpusRecord],
    *,
    rejected: int,
    duplicate_ids: int,
    failed_pages: dict[str, int],
    retries: dict[str, int],
) -> dict[str, object]:
    now = datetime.now(UTC)
    by_source = Counter(record.source for record in records)
    future_dates = sum(
        record.created_at is not None and record.created_at > now for record in records
    )
    missing_dates = sum(record.created_at is None for record in records)
    return {
        "rows": len(records),
        "rejected": rejected,
        "duplicate_ids": duplicate_ids,
        "missing_titles": sum(not record.title.strip() for record in records),
        "future_dates": future_dates,
        "missing_dates": missing_dates,
        "by_source": dict(sorted(by_source.items())),
        "failed_pages": failed_pages,
        "retries": retries,
        "complete": not failed_pages,
    }


def enforce_reject_rate(
    report: dict[str, object],
    *,
    rejected: int,
    max_reject_rate: float,
    fetched: int,
) -> None:
    if not 0 <= max_reject_rate <= 1:
        raise ValueError("max_reject_rate must be between 0 and 1")
    if report["rows"] == 0:
        raise IngestError("no valid records were loaded; see report.json")
    reject_rate = rejected / fetched if fetched else 0.0
    if reject_rate > max_reject_rate:
        raise IngestError(
            f"reject rate {reject_rate:.1%} exceeds "
            f"{max_reject_rate:.1%}; see report.json and rejects.jsonl"
        )
