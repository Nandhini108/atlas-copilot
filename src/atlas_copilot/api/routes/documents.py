"""Document listing and retrieval endpoints."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from atlas_copilot.api.deps import StoreDep
from atlas_copilot.api.schemas import DocumentOut, Page, SourceName

router = APIRouter(prefix="/documents", tags=["documents"])


@router.get("", response_model=Page[DocumentOut], summary="List corpus documents")
async def list_documents(
    store: StoreDep,
    source: SourceName | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[DocumentOut]:
    """Return a validated, optionally source-filtered document page."""
    documents, total = store.list(source=source, limit=limit, offset=offset)
    return Page[DocumentOut](
        items=[DocumentOut.model_validate(document) for document in documents],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentOut,
    responses={404: {"description": "Document not found"}},
    summary="Get one corpus document",
)
async def get_document(document_id: str, store: StoreDep) -> DocumentOut:
    """Return one normalized document or a 404 response."""
    document = store.get(document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"document {document_id!r} not found",
        )
    return DocumentOut.model_validate(document)
