import asyncio
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from atlas_copilot.api.deps import get_settings
from atlas_copilot.api.main import app
from atlas_copilot.api.routes.ingest import _get_with_retry
from atlas_copilot.ingestion.settings import IngestSettings


def _settings_for(tmp_path: Path) -> IngestSettings:
    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "vpn.md").write_text(
        "## VPN guide\nConnect to the VPN client.",
        encoding="utf-8",
    )
    csv_path = tmp_path / "tickets.csv"
    csv_path.write_text(
        "id,title,priority,category,created_at,closed_at,tags\n"
        "101,Password reset,high,identity,2026-12-01T09:00:00Z,,sso\n"
        "102,x,medium,network,2026-12-01T09:00:00Z,,\n",
        encoding="utf-8",
    )
    return IngestSettings(
        api_base_url="https://mock.atlas",
        markdown_path=kb,
        csv_path=csv_path,
        concurrency=3,
        api_retries=2,
    )


def test_ingest_loads_sources_and_documents_become_available(
    tmp_path: Path,
    monkeypatch,
) -> None:
    settings = _settings_for(tmp_path)
    monkeypatch.setattr(
        "atlas_copilot.api.deps.get_settings",
        lambda: settings,
    )
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            response = client.post(
                "/ingest",
                json={
                    "sources": ["markdown", "csv", "api"],
                    "api_items": 8,
                },
            )
            documents = client.get("/documents", params={"limit": 100})
            api_documents = client.get("/documents", params={"source": "api"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    report = response.json()
    assert report["rows"] == 9
    assert report["rejects"] == 2
    assert {item["source"] for item in report["by_source"]} == {
        "markdown",
        "csv",
        "api",
    }
    assert documents.status_code == 200
    assert documents.json()["total"] == 9
    assert api_documents.json()["total"] == 7


def test_ingest_reports_unavailable_source_if_other_source_succeeds(
    tmp_path: Path,
    monkeypatch,
) -> None:
    settings = _settings_for(tmp_path)
    settings = settings.model_copy(update={"csv_path": tmp_path / "missing.csv"})
    monkeypatch.setattr(
        "atlas_copilot.api.deps.get_settings",
        lambda: settings,
    )
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            response = client.post(
                "/ingest",
                json={"sources": ["csv", "api"], "api_items": 2},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["rows"] == 2
    assert response.json()["failures"] == ["csv: source unavailable"]
    assert response.json()["by_source"][0]["error"] == (
        "Source unavailable; check server logs."
    )


def test_ingest_rejects_empty_source_selection() -> None:
    with TestClient(app) as client:
        response = client.post("/ingest", json={"sources": []})

    assert response.status_code == 422


def test_async_retry_honors_retry_after() -> None:
    async def scenario() -> None:
        calls = 0

        async def handler(_: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
            return httpx.Response(200)

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="https://mock.atlas",
        ) as client:
            response = await _get_with_retry(
                client,
                "/item/1",
                tries=2,
                semaphore=asyncio.Semaphore(1),
            )

        assert response.status_code == 200
        assert calls == 2

    asyncio.run(scenario())


def test_async_retry_caps_concurrent_upstream_calls() -> None:
    async def scenario() -> None:
        active = 0
        peak = 0

        async def handler(_: httpx.Request) -> httpx.Response:
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            return httpx.Response(200)

        semaphore = asyncio.Semaphore(2)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
            base_url="https://mock.atlas",
        ) as client:
            await asyncio.gather(
                *(
                    _get_with_retry(
                        client,
                        f"/item/{item_id}",
                        tries=1,
                        semaphore=semaphore,
                    )
                    for item_id in range(6)
                )
            )

        assert peak == 2

    asyncio.run(scenario())
