from fastapi.testclient import TestClient

from atlas_copilot.api.deps import get_store
from atlas_copilot.api.main import app
from atlas_copilot.api.store import DocumentStore
from atlas_copilot.ingestion.schema import CorpusRecord


def _store_with_documents() -> DocumentStore:
    store = DocumentStore()
    store.upsert(
        [
            CorpusRecord(
                id="kb:vpn#1",
                source="markdown",
                kind="document",
                title="VPN guide",
                text="Connect to the VPN.",
                metadata={"owner": "it-ops"},
            ),
            CorpusRecord(
                id="ticket:42",
                source="csv",
                kind="ticket",
                title="VPN drops",
                text="VPN drops",
            ),
        ]
    )
    return store


def test_list_documents_supports_filter_and_pagination() -> None:
    store = _store_with_documents()
    app.dependency_overrides[get_store] = lambda: store
    try:
        with TestClient(app) as client:
            response = client.get(
                "/documents",
                params={"source": "markdown", "limit": 1, "offset": 0},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["limit"] == 1
    assert body["items"][0]["id"] == "kb:vpn#1"


def test_get_document_returns_document_or_404() -> None:
    store = _store_with_documents()
    app.dependency_overrides[get_store] = lambda: store
    try:
        with TestClient(app) as client:
            found = client.get("/documents/kb:vpn%231")
            missing = client.get("/documents/not-found")
    finally:
        app.dependency_overrides.clear()

    assert found.status_code == 200
    assert found.json()["metadata"] == {"owner": "it-ops"}
    assert missing.status_code == 404


def test_list_documents_validates_query_parameters() -> None:
    with TestClient(app) as client:
        invalid_limit = client.get("/documents", params={"limit": 0})
        invalid_source = client.get("/documents", params={"source": "pdf"})

    assert invalid_limit.status_code == 422
    assert invalid_source.status_code == 422
