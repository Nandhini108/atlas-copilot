"""In-memory document store for the Day 4 service layer."""

from atlas_copilot.ingestion.schema import CorpusRecord, CorpusSource


class DocumentStore:
    """Keep the latest normalized corpus in process memory."""

    def __init__(self) -> None:
        self._documents: dict[str, CorpusRecord] = {}

    def upsert(self, documents: list[CorpusRecord]) -> None:
        """Insert or replace documents by their stable corpus ID."""
        for document in documents:
            self._documents[document.id] = document

    def list(
        self,
        *,
        source: CorpusSource | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[CorpusRecord], int]:
        """Return a page and the total matching document count."""
        if limit < 1:
            raise ValueError("limit must be positive")
        if offset < 0:
            raise ValueError("offset must not be negative")

        documents = [
            document
            for document in self._documents.values()
            if source is None or document.source == source
        ]
        return documents[offset : offset + limit], len(documents)

    def get(self, document_id: str) -> CorpusRecord | None:
        """Return one document, or None when it is absent."""
        return self._documents.get(document_id)
