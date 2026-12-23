"""Document intake: shared by the JSON API and the web UI."""

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AuditAction, Document, DocumentStatus
from app.processing import process_document
from app.storage import UploadError, save_upload
from app.workflow import SYSTEM_ACTOR, record


class DuplicateDocumentError(UploadError):
    def __init__(self, existing: Document):
        self.existing = existing
        super().__init__(
            f"This file was already uploaded as document #{existing.id} "
            f"({existing.original_filename})."
        )


def intake_document(upload: UploadFile, session: Session, settings: Settings) -> Document:
    """Store an uploaded file and create its document record."""
    stored = save_upload(
        upload.file, upload.filename, settings.upload_dir, settings.max_upload_bytes
    )

    existing = session.scalar(select(Document).where(Document.sha256 == stored.sha256))
    if existing is not None:
        (settings.upload_dir / stored.stored_filename).unlink(missing_ok=True)
        raise DuplicateDocumentError(existing)

    document = Document(
        original_filename=stored.original_filename,
        stored_filename=stored.stored_filename,
        content_type=stored.content_type,
        size_bytes=stored.size_bytes,
        sha256=stored.sha256,
    )
    session.add(document)
    record(
        session,
        document,
        SYSTEM_ACTOR,
        AuditAction.UPLOADED,
        None,
        {"filename": stored.original_filename, "size_bytes": stored.size_bytes},
    )
    try:
        session.commit()
    except Exception:
        session.rollback()
        (settings.upload_dir / stored.stored_filename).unlink(missing_ok=True)
        raise
    session.refresh(document)
    # Synchronous: text PDFs process in milliseconds. Move to a background job
    # if OCR or an LLM call makes processing slow.
    return process_document(document, session, settings.upload_dir)


def list_documents(session: Session, status: DocumentStatus | None = None) -> list[Document]:
    query = select(Document).order_by(Document.uploaded_at.desc(), Document.id.desc())
    if status is not None:
        query = query.where(Document.status == status)
    return list(session.scalars(query))


def status_counts(session: Session) -> dict[DocumentStatus, int]:
    rows = session.execute(select(Document.status, func.count()).group_by(Document.status))
    counts = dict.fromkeys(DocumentStatus, 0)
    counts.update({status: count for status, count in rows})
    return counts
