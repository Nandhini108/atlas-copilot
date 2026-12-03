import pytest

from atlas_copilot.api.store import DocumentStore
from atlas_copilot.ingestion.schema import CorpusRecord, CorpusSource


def _record(
    document_id: str,
    source: CorpusSource = "markdown",
) -> CorpusRecord:
    return CorpusRecord(
        id=document_id,
        source=source,
        kind="document",
        title=f"Guide {document_id}",
        text="Useful instructions.",
    )


def test_store_upserts_and_gets_documents() -> None:
    store = DocumentStore()
    original = _record("kb:one")
    updated = original.model_copy(update={"text": "Updated instructions."})

    store.upsert([original])
    store.upsert([updated])

    assert store.get("kb:one") == updated
    assert store.get("missing") is None


def test_store_filters_and_paginates_documents() -> None:
    store = DocumentStore()
    store.upsert(
        [
            _record("kb:one"),
            _record("ticket:two", "csv"),
            _record("kb:three"),
        ]
    )

    page, total = store.list(source="markdown", limit=1, offset=1)

    assert [document.id for document in page] == ["kb:three"]
    assert total == 2


@pytest.mark.parametrize(
    ("limit", "offset"),
    [(0, 0), (1, -1)],
)
def test_store_rejects_invalid_pagination(limit: int, offset: int) -> None:
    with pytest.raises(ValueError):
        DocumentStore().list(limit=limit, offset=offset)
