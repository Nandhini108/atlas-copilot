import pytest
from pydantic import ValidationError

from atlas_copilot.api.schemas import (
    DocumentOut,
    Health,
    IngestReport,
    IngestRequest,
    Page,
    SourceReport,
)


def test_ingest_request_defaults_to_all_sources() -> None:
    request = IngestRequest()

    assert request.sources == ["markdown", "csv", "api"]
    assert request.api_items == 30


@pytest.mark.parametrize(
    "payload",
    [
        {"sources": []},
        {"sources": ["pdf"]},
        {"api_items": 0},
        {"api_items": 201},
        {"unexpected": True},
    ],
)
def test_ingest_request_rejects_invalid_values(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        IngestRequest.model_validate(payload)


def test_ingest_response_contracts_validate_nested_source_reports() -> None:
    report = IngestReport.model_validate(
        {
            "rows": 2,
            "rejects": 1,
            "failures": [],
            "by_source": [
                {"source": "csv", "rows": 2, "rejects": 1},
            ],
        }
    )

    assert report.by_source == [SourceReport(source="csv", rows=2, rejects=1)]


def test_document_page_and_health_contracts() -> None:
    document = DocumentOut(
        id="kb:vpn#1",
        source="markdown",
        kind="document",
        title="VPN guide",
        text="Connect to the VPN.",
        metadata={"owner": "it-ops"},
    )
    page = Page[DocumentOut](items=[document], total=1, limit=20, offset=0)
    health = Health(status="ok", version="0.4.0")

    assert page.items[0].metadata == {"owner": "it-ops"}
    assert page.total == 1
    assert health.status == "ok"
