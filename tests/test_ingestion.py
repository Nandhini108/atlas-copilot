import json
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from atlas_copilot.ingestion.http import IngestError, backoff, fetch_pages
from atlas_copilot.ingestion.pipeline import run
from atlas_copilot.ingestion.schema import CsvTicketInput, SourceIssue, TicketInput
from atlas_copilot.ingestion.settings import IngestSettings, create_api_client
from atlas_copilot.ingestion.sources import ApiSource, CsvSource, MarkdownSource


def _client(handler) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://atlas.test",
        timeout=1.0,
    )


def test_markdown_source_splits_sections_and_reads_front_matter(tmp_path: Path) -> None:
    folder = tmp_path / "kb"
    folder.mkdir()
    (folder / "vpn.md").write_text(
        "---\nowner: it-ops\ntags: [vpn, network]\nupdated: 2026-11-02\n---\n"
        "# VPN guide\n\n## Setup\nConnect to the VPN.\n"
        "\n## Troubleshooting\nRestart.\n",
        encoding="utf-8",
    )

    records = list(MarkdownSource(folder).load())

    assert len(records) == 2
    assert records[0]["id"] == "kb:vpn#1"
    assert records[0]["title"] == "Setup"
    assert records[0]["text"] == "Connect to the VPN."
    assert records[0]["metadata"]["owner"] == "it-ops"
    assert records[0]["metadata"]["tags"] == "vpn; network"


def test_markdown_source_yields_issue_for_malformed_front_matter(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "kb"
    folder.mkdir()
    (folder / "bad.md").write_text("---\n- not a mapping\n---\n", encoding="utf-8")

    issue = next(iter(MarkdownSource(folder).load()))

    assert isinstance(issue, SourceIssue)
    assert issue.record_id == "bad"
    assert "could not parse" in issue.message


def test_markdown_source_without_sections_keeps_whole_document(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "kb"
    folder.mkdir()
    (folder / "one.md").write_text(
        "# A short guide\n\nFull article text.",
        encoding="utf-8",
    )

    records = list(MarkdownSource(folder).load())

    assert len(records) == 1
    assert records[0]["title"] == "A short guide"
    assert records[0]["text"] == "# A short guide\n\nFull article text."


def test_csv_source_handles_bom_and_rows_with_extra_columns(tmp_path: Path) -> None:
    path = tmp_path / "tickets.csv"
    path.write_text(
        "id,title,priority,created_at,extra\n1,VPN issue,high,2026-12-01,ignored\n"
        "2,Login issue,low,2026-12-02,ignored,extra\n",
        encoding="utf-8-sig",
    )

    rows = list(CsvSource(path).load())

    assert rows[0]["id"] == "1"
    assert rows[1]["title"] == "Login issue"
    assert None not in rows[1]


def test_csv_source_requires_identifier_and_title_columns(tmp_path: Path) -> None:
    path = tmp_path / "tickets.csv"
    path.write_text("ticket,title\n1,VPN\n", encoding="utf-8")

    with pytest.raises(ValueError, match="required columns"):
        list(CsvSource(path).load())


def test_ticket_input_normalizes_variants_and_rejects_bad_dates() -> None:
    ticket = CsvTicketInput.model_validate(
        {
            "id": "42",
            "title": "  VPN down ",
            "priority": " HIGH ",
            "created_at": "2026/11/02 09:30",
            "tags": "vpn; network",
            "extra": "ignored",
        }
    )
    assert ticket.id == 42
    assert ticket.title == "VPN down"
    assert ticket.priority == "high"
    assert ticket.created_at is not None
    assert ticket.created_at.utcoffset().total_seconds() == 0
    assert ticket.tags == ("vpn", "network")

    with pytest.raises(ValidationError):
        CsvTicketInput.model_validate(
            {"id": 1, "title": "VPN down", "created_at": "not a date"}
        )


def test_ticket_input_handles_aliases_and_cross_field_validation() -> None:
    assert (
        TicketInput.model_validate(
            {"id": 1, "title": "VPN down", "priority": "urgent"}
        ).priority
        == "high"
    )
    with pytest.raises(ValidationError, match="closed_at is before created_at"):
        TicketInput.model_validate(
            {
                "id": 1,
                "title": "VPN down",
                "created_at": "2026-12-02T00:00:00Z",
                "closed_at": "2026-12-01T00:00:00Z",
            }
        )


def test_fetch_pages_retries_429_using_retry_after(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    waits: list[float] = []
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": "3"})
        return httpx.Response(200, json={"items": [{"id": 1}], "next_page": None})

    monkeypatch.setattr("atlas_copilot.ingestion.http.time.sleep", waits.append)
    with _client(handler) as client:
        result = fetch_pages(client, "/tickets")

    assert result.items == [{"id": 1}]
    assert result.failed_page is None
    assert result.retries == 1
    assert waits == [3.0]


def test_fetch_pages_keeps_previous_pages_when_retries_exhausted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("atlas_copilot.ingestion.http.time.sleep", lambda _: None)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["page"] == "1":
            return httpx.Response(
                200,
                json={"items": [{"id": 1}], "next_page": 2},
            )
        return httpx.Response(503)

    with _client(handler) as client:
        result = fetch_pages(client, "/tickets", tries=2)

    assert result.items == [{"id": 1}]
    assert result.failed_page == 2
    assert result.retries == 1


def test_fetch_pages_does_not_retry_other_client_errors() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(404)

    with _client(handler) as client, pytest.raises(httpx.HTTPStatusError):
        fetch_pages(client, "/tickets")

    assert calls == 1


def test_fetch_pages_retries_timeout_and_reports_gap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("atlas_copilot.ingestion.http.time.sleep", lambda _: None)

    def handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("too slow")

    with _client(handler) as client:
        result = fetch_pages(client, "/tickets", tries=3)

    assert result.items == []
    assert result.failed_page == 1
    assert result.retries == 2


def test_fetch_pages_rejects_bad_envelopes_and_repeated_pages() -> None:
    def bad_envelope(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": {}, "next_page": None})

    with (
        _client(bad_envelope) as client,
        pytest.raises(IngestError, match="items list"),
    ):
        fetch_pages(client, "/tickets")

    def repeated_page(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": [], "next_page": 1})

    with (
        _client(repeated_page) as client,
        pytest.raises(IngestError, match="repeated page"),
    ):
        fetch_pages(client, "/tickets")


def test_backoff_uses_retry_after_and_caps_invalid_headers() -> None:
    response = httpx.Response(429, headers={"Retry-After": "100"})
    assert backoff(1, response, cap=10) == 10
    assert 0 <= backoff(1, httpx.Response(429, headers={"Retry-After": "invalid"})) <= 2


def test_settings_mask_secret_and_create_client() -> None:
    settings = IngestSettings(
        api_base_url="https://atlas.test",
        api_token="example-token",
        api_timeout_seconds=2,
    )

    assert "example-token" not in repr(settings)
    with create_api_client(settings) as client:
        assert client.headers["Authorization"].startswith("Bearer ")
        assert client.timeout.read == 2


def test_settings_treat_empty_token_as_unset() -> None:
    settings = IngestSettings(api_token="")

    assert settings.api_token is None
    with create_api_client(settings) as client:
        assert "Authorization" not in client.headers


def test_settings_reject_invalid_limits() -> None:
    with pytest.raises(ValidationError):
        IngestSettings(api_retries=-1)
    with pytest.raises(ValidationError):
        IngestSettings(max_reject_rate=1.1)


def test_run_normalizes_sources_rejects_bad_rows_and_deduplicates(
    tmp_path: Path,
) -> None:
    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "vpn.md").write_text(
        "---\nowner: it-ops\nupdated: 2026-11-02\n---\n"
        "## VPN guide\nConnect to the VPN.\n",
        encoding="utf-8",
    )
    csv_path = tmp_path / "tickets.csv"
    csv_path.write_text(
        "id,title,priority,category,created_at,closed_at,tags\n"
        "1,Password reset,HIGH,identity,2026/12/01 09:00,,sso; auth\n"
        "bad,Invalid ticket,medium,identity,2026-12-01,,\n",
        encoding="utf-8-sig",
    )

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": 1,
                        "title": "VPN drops",
                        "priority": "medium",
                        "created_at": "2026-12-02T00:00:00Z",
                    },
                    {"id": "bad", "title": "Invalid API row"},
                ],
                "next_page": None,
            },
        )

    with _client(handler) as client:
        report = run(
            [MarkdownSource(kb), CsvSource(csv_path), ApiSource(client)],
            tmp_path / "output",
            settings=IngestSettings(max_reject_rate=0.5),
        )

    output = tmp_path / "output"
    corpus = [
        json.loads(line) for line in (output / "corpus.jsonl").read_text().splitlines()
    ]
    rejects = [
        json.loads(line) for line in (output / "rejects.jsonl").read_text().splitlines()
    ]
    assert report["rows"] == 2
    assert report["rejected"] == 2
    assert report["duplicate_ids"] == 1
    assert len(corpus) == 2
    ticket = next(item for item in corpus if item["kind"] == "ticket")
    assert ticket["title"] == "VPN drops"
    assert len(rejects) == 2
    assert all("input" not in error for reject in rejects for error in reject["errors"])


def test_run_does_not_publish_when_api_is_partial(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["page"] == "1":
            return httpx.Response(
                200,
                json={"items": [{"id": 1, "title": "VPN down"}], "next_page": 2},
            )
        return httpx.Response(503)

    output = tmp_path / "output"
    output.mkdir()
    (output / "corpus.jsonl").write_text("stale corpus\n", encoding="utf-8")
    with _client(handler) as client:
        report = run(
            [ApiSource(client, tries=1)],
            output,
        )

    assert report["complete"] is False
    assert report["publishable"] is False
    assert report["failed_pages"] == {"api": 2}
    assert not (output / "corpus.jsonl").exists()
    assert (output / "report.json").exists()


def test_run_enforces_reject_rate_and_keeps_diagnostics(tmp_path: Path) -> None:
    path = tmp_path / "tickets.csv"
    path.write_text(
        "id,title,created_at\n1,x,2026-12-01\n",
        encoding="utf-8",
    )
    with path.open("a", encoding="utf-8") as file:
        file.write("2,VPN down,2026-12-01\n")

    with pytest.raises(IngestError, match="reject rate"):
        run(
            [CsvSource(path)],
            tmp_path / "output",
            settings=IngestSettings(max_reject_rate=0),
        )

    assert not (tmp_path / "output" / "corpus.jsonl").exists()
    assert (tmp_path / "output" / "rejects.jsonl").exists()


def test_run_rejects_an_empty_corpus(tmp_path: Path) -> None:
    path = tmp_path / "tickets.csv"
    path.write_text("id,title,created_at\n", encoding="utf-8")

    with pytest.raises(IngestError, match="no valid records"):
        run([CsvSource(path)], tmp_path / "output")

    assert (tmp_path / "output" / "report.json").exists()
