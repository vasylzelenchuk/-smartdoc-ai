"""JSON API for documents and the review workflow."""

from typing import Annotated

from fastapi import APIRouter, Body, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.config import SettingsDep
from app.db import SessionDep
from app.models import AuditEvent, Document, DocumentStatus
from app.processing import process_document
from app.schemas import (
    ApproveIn,
    AuditEventOut,
    CorrectionIn,
    DocumentDetailOut,
    DocumentOut,
    RejectIn,
    ReprocessIn,
)
from app.services import DuplicateDocumentError, intake_document, list_documents, status_counts
from app.storage import UploadError
from app.workflow import (
    SYSTEM_ACTOR,
    InvalidInputError,
    WorkflowError,
    approve,
    clean_actor,
    correct_fields,
    reject,
)

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _get_or_404(session: SessionDep, document_id: int) -> Document:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    return document


def _run(action):
    """Map workflow exceptions to HTTP errors."""
    try:
        return action()
    except InvalidInputError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, {"message": str(exc), "errors": exc.errors}
        ) from exc
    except WorkflowError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.post("", response_model=DocumentDetailOut, status_code=status.HTTP_201_CREATED)
def upload_document(file: UploadFile, session: SessionDep, settings: SettingsDep) -> Document:
    """Upload a PDF, PNG or JPEG document; it is processed immediately."""
    try:
        return intake_document(file, session, settings)
    except DuplicateDocumentError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except UploadError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc


@router.get("", response_model=list[DocumentOut])
def get_documents(
    session: SessionDep,
    status_filter: Annotated[DocumentStatus | None, Query(alias="status")] = None,
) -> list[Document]:
    """List documents, newest first, optionally filtered by status."""
    return list_documents(session, status_filter)


@router.get("/stats", response_model=dict[DocumentStatus, int])
def get_stats(session: SessionDep) -> dict[DocumentStatus, int]:
    """Number of documents per status."""
    return status_counts(session)


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document(document_id: int, session: SessionDep) -> Document:
    """Document with current field values, original extraction and validation issues."""
    return _get_or_404(session, document_id)


@router.get("/{document_id}/history", response_model=list[AuditEventOut])
def get_history(document_id: int, session: SessionDep) -> list[AuditEvent]:
    """Audit trail of the document, oldest first."""
    return _get_or_404(session, document_id).events


@router.patch("/{document_id}/fields", response_model=DocumentDetailOut)
def patch_fields(document_id: int, body: CorrectionIn, session: SessionDep) -> Document:
    """Correct field values. The document is re-validated and its status recomputed."""
    document = _get_or_404(session, document_id)
    updates = body.fields.model_dump(exclude_unset=True)
    return _run(lambda: correct_fields(session, document, updates, body.reviewer, body.version))


@router.post("/{document_id}/approve", response_model=DocumentDetailOut)
def approve_document(document_id: int, body: ApproveIn, session: SessionDep) -> Document:
    """Approve a document that has no validation errors."""
    document = _get_or_404(session, document_id)
    return _run(lambda: approve(session, document, body.reviewer, body.version, body.comment))


@router.post("/{document_id}/reject", response_model=DocumentDetailOut)
def reject_document(document_id: int, body: RejectIn, session: SessionDep) -> Document:
    """Reject a document; a reason is required."""
    document = _get_or_404(session, document_id)
    return _run(lambda: reject(session, document, body.reviewer, body.version, body.reason))


@router.post("/{document_id}/process", response_model=DocumentDetailOut)
def reprocess_document(
    document_id: int,
    session: SessionDep,
    settings: SettingsDep,
    body: Annotated[ReprocessIn | None, Body()] = None,
) -> Document:
    """Run extraction and validation again. Replaces current values, including corrections.
    Not allowed for approved or rejected documents."""
    document = _get_or_404(session, document_id)
    body = body or ReprocessIn()

    def action():
        actor = clean_actor(body.reviewer) if body.reviewer else SYSTEM_ACTOR
        return process_document(
            document, session, settings.upload_dir, actor=actor, expected_version=body.version
        )

    return _run(action)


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
