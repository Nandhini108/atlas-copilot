from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta

import pytest

from atlas_copilot.errors import (
    AtlasError,
    EntityNotFoundError,
    FatalAtlasError,
    InvalidAgentRun,
    InvalidAnswer,
    InvalidDocument,
    InvalidTicket,
    RecoverableAtlasError,
)
from atlas_copilot.models import AgentRun, Answer, Document, Ticket
from atlas_copilot.models.ticket import parse_priority


def test_ticket_defaults_and_utc_timestamp() -> None:
    ticket = Ticket(1, "VPN down")

    assert ticket.priority == "medium"
    assert ticket.status == "open"
    assert ticket.tags == ()
    assert ticket.created_at.tzinfo == UTC


def test_ticket_accepts_custom_priority_and_tags() -> None:
    ticket = Ticket(2, "Login issue", "high", tags=("auth", "urgent"))

    assert ticket.priority == "high"
    assert ticket.tags == ("auth", "urgent")


@pytest.mark.parametrize("ticket_id", [0, -1])
def test_ticket_rejects_non_positive_id(ticket_id: int) -> None:
    with pytest.raises(InvalidTicket):
        Ticket(ticket_id, "VPN down")


@pytest.mark.parametrize("title", ["", "  "])
def test_ticket_rejects_blank_title(title: str) -> None:
    with pytest.raises(InvalidTicket):
        Ticket(1, title)


def test_parse_priority_rejects_unknown_value() -> None:
    with pytest.raises(InvalidTicket, match="bad priority"):
        parse_priority("urgent")


def test_ticket_from_row_parses_and_normalizes_values() -> None:
    ticket = Ticket.from_row({"id": "42", "title": "  VPN down ", "priority": "high"})

    assert (ticket.id, ticket.title, ticket.priority) == (42, "VPN down", "high")


def test_ticket_from_row_uses_default_priority() -> None:
    assert Ticket.from_row({"id": "7", "title": "Printer issue"}).priority == "medium"


def test_ticket_from_row_rejects_missing_or_invalid_fields() -> None:
    with pytest.raises(InvalidTicket, match="bad row"):
        Ticket.from_row({"title": "Missing id"})
    with pytest.raises(InvalidTicket, match="bad row"):
        Ticket.from_row({"id": "not-an-int", "title": "Bad id"})


def test_ticket_from_row_rejects_unknown_priority() -> None:
    with pytest.raises(InvalidTicket, match="bad priority"):
        Ticket.from_row({"id": "8", "title": "VPN down", "priority": "urgent"})


def test_ticket_close_returns_a_new_closed_ticket() -> None:
    ticket = Ticket(1, "VPN down")
    closed = ticket.close()

    assert ticket.status == "open"
    assert closed.status == "closed"
    assert closed.id == ticket.id
    with pytest.raises(FrozenInstanceError):
        ticket.status = "closed"  # type: ignore[misc]


def test_document_accepts_content() -> None:
    document = Document("kb-1", "VPN guide", "Reconnect the tunnel.", "kb://vpn")

    assert document.text == "Reconnect the tunnel."


def test_document_rejects_blank_content() -> None:
    with pytest.raises(InvalidDocument, match="has no text"):
        Document("kb-1", "VPN guide", "  ", "kb://vpn")


def test_answer_accepts_citations_and_confidence() -> None:
    answer = Answer("How do I reconnect?", "Restart the VPN.", ("kb-1",), 0.9)

    assert answer.citations == ("kb-1",)
    assert answer.confidence == 0.9


@pytest.mark.parametrize("question", ["", "  "])
def test_answer_rejects_blank_question(question: str) -> None:
    with pytest.raises(InvalidAnswer, match="question"):
        Answer(question, "An answer.")


def test_answer_rejects_blank_text() -> None:
    with pytest.raises(InvalidAnswer, match="answer text"):
        Answer("A question?", " ")


def test_answer_rejects_blank_citation() -> None:
    with pytest.raises(InvalidAnswer, match="citations"):
        Answer("A question?", "An answer.", (" ",))


@pytest.mark.parametrize("confidence", [-0.1, 1.1, float("nan"), float("inf")])
def test_answer_rejects_invalid_confidence(confidence: float) -> None:
    with pytest.raises(InvalidAnswer, match="confidence"):
        Answer("A question?", "An answer.", confidence=confidence)


def test_agent_run_defaults_to_pending_with_utc_timestamp() -> None:
    run = AgentRun("run-1", "triage")

    assert run.status == "pending"
    assert run.started_at.tzinfo == UTC
    assert run.finished_at is None


def test_agent_run_accepts_valid_finish_time() -> None:
    started_at = datetime(2026, 12, 1, tzinfo=UTC)
    finished_at = started_at + timedelta(minutes=1)

    run = AgentRun(
        "run-2",
        "resolver",
        status="succeeded",
        started_at=started_at,
        finished_at=finished_at,
    )

    assert run.finished_at == finished_at


@pytest.mark.parametrize(
    ("run_id", "agent_name"),
    [("", "triage"), ("run-1", "  ")],
)
def test_agent_run_rejects_blank_identifiers(run_id: str, agent_name: str) -> None:
    with pytest.raises(InvalidAgentRun):
        AgentRun(run_id, agent_name)


def test_agent_run_rejects_invalid_status() -> None:
    with pytest.raises(InvalidAgentRun, match="invalid status"):
        AgentRun("run-1", "triage", status="done")  # type: ignore[arg-type]


def test_agent_run_rejects_naive_start_time() -> None:
    with pytest.raises(InvalidAgentRun, match="started_at"):
        AgentRun("run-1", "triage", started_at=datetime(2026, 12, 1))


def test_agent_run_rejects_naive_finish_time() -> None:
    with pytest.raises(InvalidAgentRun, match="finished_at"):
        AgentRun(
            "run-1",
            "triage",
            finished_at=datetime(2026, 12, 1),
        )


def test_agent_run_rejects_finish_before_start() -> None:
    started_at = datetime(2026, 12, 1, tzinfo=UTC)

    with pytest.raises(InvalidAgentRun, match="cannot precede"):
        AgentRun(
            "run-1",
            "triage",
            started_at=started_at,
            finished_at=started_at - timedelta(seconds=1),
        )


def test_error_hierarchy_has_recoverable_and_fatal_categories() -> None:
    assert issubclass(RecoverableAtlasError, AtlasError)
    assert issubclass(FatalAtlasError, AtlasError)
    assert issubclass(EntityNotFoundError, RecoverableAtlasError)
