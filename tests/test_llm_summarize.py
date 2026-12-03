import asyncio
import json
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import AsyncOpenAI
from pydantic import ValidationError

from atlas_copilot.api import deps
from atlas_copilot.api.main import app
from atlas_copilot.api.schemas import TicketSummary
from atlas_copilot.api.store import DocumentStore
from atlas_copilot.ingestion.schema import CorpusRecord
from atlas_copilot.ingestion.settings import IngestSettings
from atlas_copilot.llm.fake import FakeLLM
from atlas_copilot.llm.openai_compat import OpenAICompatible
from atlas_copilot.llm.service import (
    Budget,
    BudgetExceeded,
    CallUsage,
    InvalidModelOutput,
    ModelProviderError,
    ModelResponseError,
    SummaryService,
)
from atlas_copilot.llm.telemetry import TelemetryWriter

GOOD_SUMMARY = json.dumps(
    {
        "severity": "high",
        "category": "network",
        "entities": [{"kind": "system", "value": "VPN"}],
        "summary": "The VPN disconnects repeatedly.",
    }
)
TICKET_TEXT = "The VPN disconnects every few minutes for our support team."


def test_openai_adapter_requests_strict_schema_and_normalizes_usage() -> None:
    async def scenario() -> None:
        captured: dict[str, object] = {}

        async def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl-test",
                    "object": "chat.completion",
                    "created": 1,
                    "model": "gpt-4o-mini",
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": GOOD_SUMMARY,
                                "refusal": None,
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 23,
                        "completion_tokens": 11,
                        "total_tokens": 34,
                    },
                },
            )

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as http_client:
            sdk = AsyncOpenAI(
                api_key="offline-test-key",
                base_url="https://mock.local/v1",
                http_client=http_client,
                max_retries=0,
            )
            reply = await OpenAICompatible(sdk, "gpt-4o-mini").complete(
                [{"role": "user", "content": TICKET_TEXT}],
                schema=TicketSummary,
            )
            await sdk.close()

        assert reply.text == GOOD_SUMMARY
        assert reply.input_tokens == 23
        assert reply.output_tokens == 11
        assert captured["response_format"]["json_schema"]["strict"] is True

    asyncio.run(scenario())


def _budget(
    *,
    cap: float = 0.5,
    max_call: float = 0.05,
) -> Budget:
    return Budget(
        cap_usd=cap,
        max_call_usd=max_call,
        input_price_per_million_usd=0.15,
        output_price_per_million_usd=0.6,
    )


def test_llm_settings_treat_empty_key_and_base_url_as_unset() -> None:
    settings = IngestSettings(
        _env_file=None,
        llm_api_key="",
        llm_base_url=" ",
    )

    assert settings.llm_api_key is None
    assert settings.llm_base_url is None


def test_llm_settings_reject_mismatched_model_pricing() -> None:
    with pytest.raises(ValidationError, match="PRICING_MODEL must match"):
        IngestSettings(
            _env_file=None,
            llm_model="custom-model",
        )


def test_summary_service_retries_invalid_output_with_correction() -> None:
    async def scenario() -> None:
        fake = FakeLLM("not JSON", GOOD_SUMMARY)
        usage = CallUsage()
        service = SummaryService(fake, _budget(), 3, 400, usage)

        result = await service.summarize(TICKET_TEXT)

        assert result.severity == "high"
        assert fake.calls == 2
        assert usage.attempts == 2
        assert "did not match" in fake.seen_messages[1][-1]["content"]
        assert usage.cost_usd > 0

    asyncio.run(scenario())


def test_summary_service_stops_after_bounded_invalid_output_attempts() -> None:
    async def scenario() -> None:
        fake = FakeLLM("invalid", "{}", "still invalid", GOOD_SUMMARY)
        usage = CallUsage()
        service = SummaryService(fake, _budget(), 3, 400, usage)

        with pytest.raises(InvalidModelOutput):
            await service.summarize(TICKET_TEXT)

        assert fake.calls == 3
        assert usage.attempts == 3

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("reply_options", "message"),
    [
        ({"refusal": "not allowed"}, "refused"),
        ({"finish_reason": "length"}, "truncated"),
        ({}, "empty"),
    ],
)
def test_summary_service_does_not_retry_refusals_truncation_or_empty_output(
    reply_options: dict[str, str],
    message: str,
) -> None:
    class RespondingFake(FakeLLM):
        async def complete(self, messages, **kwargs):
            reply = await super().complete(messages, **kwargs)
            return replace(reply, **reply_options)

    async def scenario() -> None:
        first_response = "" if message == "empty" else GOOD_SUMMARY
        fake = RespondingFake(first_response, GOOD_SUMMARY)
        service = SummaryService(fake, _budget(), 3, 400)
        with pytest.raises(ModelResponseError, match=message):
            await service.summarize(TICKET_TEXT)
        assert fake.calls == 1

    asyncio.run(scenario())


def test_summary_service_enforces_cost_limit_before_provider_call() -> None:
    async def scenario() -> None:
        fake = FakeLLM(GOOD_SUMMARY)
        service = SummaryService(
            fake,
            _budget(max_call=0.000001),
            3,
            400,
        )
        with pytest.raises(BudgetExceeded):
            await service.summarize(TICKET_TEXT)
        assert fake.calls == 0

    asyncio.run(scenario())


def test_summary_service_accounts_for_unknown_provider_cost() -> None:
    async def scenario() -> None:
        budget = _budget()
        service = SummaryService(
            FakeLLM(RuntimeError("provider failed")),
            budget,
            3,
            400,
        )
        with pytest.raises(ModelProviderError):
            await service.summarize(TICKET_TEXT)
        assert budget.spent_usd > 0
        assert service.usage.attempts == 1

    asyncio.run(scenario())


def test_budget_reservations_are_atomic() -> None:
    async def scenario() -> None:
        budget = _budget(cap=0.0005)

        async def reserve() -> bool:
            try:
                await budget.reserve(
                    input_bytes=500,
                    max_output_tokens=400,
                    replies=[],
                )
                return True
            except BudgetExceeded:
                return False

        results = await asyncio.gather(reserve(), reserve())
        assert sorted(results) == [False, True]

    asyncio.run(scenario())


@pytest.fixture
def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    settings = IngestSettings(
        _env_file=None,
        api_base_url="https://mock.atlas",
        llm_api_key=None,
        telemetry_path=tmp_path / "telemetry.jsonl",
    )
    budget = _budget()
    providers: dict[str, FakeLLM] = {"llm": FakeLLM(GOOD_SUMMARY)}
    store = DocumentStore()
    store.upsert(
        [
            CorpusRecord(
                id="ticket:42",
                source="csv",
                kind="ticket",
                title="VPN drops",
                text=TICKET_TEXT,
            ),
            CorpusRecord(
                id="kb:vpn",
                source="markdown",
                kind="document",
                title="VPN guide",
                text="Connect to the VPN.",
            ),
        ]
    )
    settings_dependency = deps.get_settings
    monkeypatch.setattr(deps, "get_settings", lambda: settings)
    app.dependency_overrides[settings_dependency] = lambda: settings
    app.dependency_overrides[deps.get_llm] = lambda: providers["llm"]
    app.dependency_overrides[deps.get_budget] = lambda: budget
    app.dependency_overrides[deps.get_store] = lambda: store
    app.dependency_overrides[deps.get_telemetry_writer] = lambda: TelemetryWriter(
        settings.telemetry_path
    )
    try:
        with TestClient(app) as client:
            yield client, providers, settings
    finally:
        app.dependency_overrides.clear()


def test_summarize_endpoint_returns_validated_summary_and_persists_telemetry(
    api_client,
) -> None:
    client, _, settings = api_client

    response = client.post("/summarize", json={"text": TICKET_TEXT})

    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["severity"] == "high"
    assert body["telemetry"]["attempts"] == 1
    assert body["telemetry"]["input_tokens"] > 0
    assert body["telemetry"]["cost_usd"] > 0
    saved = settings.telemetry_path.read_text(encoding="utf-8")
    assert TICKET_TEXT not in saved
    assert json.loads(saved)["outcome"] == "ok"


def test_summarize_endpoint_returns_503_when_provider_is_not_configured(
    api_client,
) -> None:
    client, _, _ = api_client
    app.dependency_overrides.pop(deps.get_llm)

    response = client.post("/summarize", json={"text": TICKET_TEXT})

    assert response.status_code == 503


def test_summarize_endpoint_supports_documents_and_rejects_missing_or_non_ticket(
    api_client,
) -> None:
    client, _, _ = api_client

    found = client.post("/summarize", json={"document_id": "ticket:42"})
    missing = client.post("/summarize", json={"document_id": "ticket:404"})
    not_ticket = client.post("/summarize", json={"document_id": "kb:vpn"})

    assert found.status_code == 200
    assert missing.status_code == 404
    assert not_ticket.status_code == 422


def test_summarize_endpoint_records_invalid_output_and_provider_failures(
    api_client,
) -> None:
    client, providers, settings = api_client
    providers["llm"] = FakeLLM("not JSON", "also not JSON", "nope")

    invalid = client.post("/summarize", json={"text": TICKET_TEXT})
    providers["llm"] = FakeLLM(RuntimeError("private provider details"))
    failed = client.post("/summarize", json={"text": TICKET_TEXT})

    assert invalid.status_code == 502
    assert failed.status_code == 503
    rows = [
        json.loads(line)
        for line in settings.telemetry_path.read_text(encoding="utf-8").splitlines()
    ]
    assert [row["outcome"] for row in rows] == [
        "invalid_output",
        "provider_error",
    ]
    assert all("private provider details" not in json.dumps(row) for row in rows)


def test_summarize_endpoint_maps_cost_exhaustion_and_timeout_to_http_errors(
    api_client,
) -> None:
    client, providers, settings = api_client
    app.dependency_overrides[deps.get_budget] = lambda: _budget(max_call=0.000001)
    exhausted = client.post("/summarize", json={"text": TICKET_TEXT})
    app.dependency_overrides[deps.get_budget] = lambda: _budget()
    settings.llm_timeout_seconds = 0.01
    providers["llm"] = FakeLLM(GOOD_SUMMARY, delay=0.1)

    timed_out = client.post("/summarize", json={"text": TICKET_TEXT})

    assert exhausted.status_code == 429
    assert timed_out.status_code == 504
