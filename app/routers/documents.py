"""JSON API for documents."""

from fastapi import APIRouter, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from app.config import SettingsDep
from app.db import SessionDep
from app.models import Document
from app.schemas import DocumentOut
from app.services import DuplicateDocumentError, intake_document, list_documents
from app.storage import UploadError

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _get_or_404(session: SessionDep, document_id: int) -> Document:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    return document


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(file: UploadFile, session: SessionDep, settings: SettingsDep) -> Document:
    """Upload a PDF, PNG or JPEG document."""
    try:
        return intake_document(file, session, settings)
    except DuplicateDocumentError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except UploadError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


@router.get("", response_model=list[DocumentOut])
def get_documents(session: SessionDep) -> list[Document]:
    """List documents, newest first."""
    return list_documents(session)


@router.get("/{document_id}", response_model=DocumentOut)
def get_document(document_id: int, session: SessionDep) -> Document:
    return _get_or_404(session, document_id)


@router.get("/{document_id}/file")
def get_document_file(document_id: int, session: SessionDep, settings: SettingsDep) -> FileResponse:
    """Return the stored file for viewing in the browser."""
    document = _get_or_404(session, document_id)
    path = settings.upload_dir / document.stored_filename
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Stored file is missing.")
    return FileResponse(
        path,
        media_type=document.content_type,
        filename=document.original_filename,
        content_disposition_type="inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )
