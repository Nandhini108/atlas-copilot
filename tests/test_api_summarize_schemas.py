from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from atlas_copilot.api.schemas import (
    SummarizeIn,
    SummarizeOut,
    SummaryEntity,
    SummaryTelemetry,
    TicketSummary,
)


def test_summarize_request_accepts_one_input_kind() -> None:
    assert SummarizeIn(text="The VPN disconnects every few minutes.").text
    assert SummarizeIn(document_id="ticket:42").document_id == "ticket:42"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"text": "The VPN disconnects every few minutes.", "document_id": "ticket:42"},
        {"text": "short"},
        {"document_id": ""},
        {"text": "The VPN disconnects every few minutes.", "unexpected": True},
    ],
)
def test_summarize_request_rejects_invalid_input(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        SummarizeIn.model_validate(payload)


def test_ticket_summary_accepts_structured_data_and_empty_entities() -> None:
    summary = TicketSummary.model_validate(
        {
            "severity": "high",
            "category": "network",
            "entities": [{"kind": "system", "value": "VPN"}],
            "summary": "The VPN disconnects repeatedly.",
        }
    )
    no_entities = TicketSummary(
        severity="low",
        category="other",
        entities=[],
        summary="The user asked a general support question.",
    )

    assert summary.entities == [SummaryEntity(kind="system", value="VPN")]
    assert no_entities.entities == []


@pytest.mark.parametrize(
    "payload",
    [
        {
            "severity": "urgent",
            "category": "network",
            "entities": [],
            "summary": "VPN issue.",
        },
        {
            "severity": "high",
            "category": "network",
            "entities": [{"kind": "unsupported", "value": "thing"}],
            "summary": "VPN issue.",
        },
        {
            "severity": "high",
            "category": "network",
            "entities": [],
            "summary": "VPN issue.",
            "extra": "not allowed",
        },
        {
            "severity": "high",
            "category": "network",
            "entities": [{"kind": "system", "value": " "}],
            "summary": "VPN issue.",
        },
        {
            "severity": "high",
            "category": "network",
            "entities": [],
            "summary": " ",
        },
    ],
)
def test_ticket_summary_rejects_invalid_model_output(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        TicketSummary.model_validate(payload)


def test_summarize_response_includes_telemetry_without_prompt_content() -> None:
    response = SummarizeOut(
        summary=TicketSummary(
            severity="medium",
            category="access",
            entities=[],
            summary="The user cannot access the service.",
        ),
        telemetry=SummaryTelemetry(
            request_id=uuid4(),
            timestamp=datetime.now(UTC),
            model="fake",
            input_tokens=42,
            output_tokens=16,
            cost_usd=0.00001,
            latency_ms=20,
            attempts=1,
            outcome="ok",
        ),
    )

    payload = response.model_dump(mode="json")
    assert payload["telemetry"]["input_tokens"] == 42
    assert "prompt" not in payload["telemetry"]
    assert "text" not in payload["telemetry"]
