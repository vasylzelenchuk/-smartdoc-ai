"""Document intake: shared by the JSON API and the web UI."""

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Document
from app.processing import process_document
from app.storage import UploadError, save_upload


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


def list_documents(session: Session) -> list[Document]:
    return list(session.scalars(select(Document).order_by(Document.uploaded_at.desc())))
