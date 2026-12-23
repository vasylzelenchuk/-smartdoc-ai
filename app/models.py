"""Database models."""

import enum
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, Integer, String, Text, TypeDecorator
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class DocumentStatus(enum.StrEnum):
    UPLOADED = "uploaded"
    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"  # validation errors or extraction failed
    READY_FOR_REVIEW = "ready_for_review"  # no errors; still requires human approval
    APPROVED = "approved"
    REJECTED = "rejected"


def _utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """Stores datetimes as UTC and always returns timezone-aware values.

    SQLite does not keep timezone information, so it is restored on read.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetimes are not allowed; use timezone-aware UTC values.")
        return value.astimezone(UTC)

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    # Server-generated name inside the upload directory; never derived from user input.
    stored_filename: Mapped[str] = mapped_column(String(64), unique=True)
    content_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[DocumentStatus] = mapped_column(
        Enum(DocumentStatus, native_enum=False, length=32), default=DocumentStatus.UPLOADED
    )
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_utcnow)

    # Processing results (Phase 3). Stored as JSON produced by the pydantic models
    # in app.invoice / app.validation.
    extracted_text: Mapped[str | None] = mapped_column(Text, default=None)
    extraction: Mapped[dict | None] = mapped_column(JSON, default=None)
    issues: Mapped[list | None] = mapped_column(JSON, default=None)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), default=None)

    # Current invoice values (Phase 4): starts as the extractor's output, then holds
    # reviewer corrections. `extraction` keeps the original machine output unchanged.
    fields: Mapped[dict | None] = mapped_column(JSON, default=None)
    # Optimistic locking: incremented on every update; clients send the version they saw.
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    # Set once the approved document is included in an export batch (Phase 5).
    export_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("export_batches.id"), index=True, default=None
    )
    export_batch: Mapped["ExportBatch | None"] = relationship(back_populates="documents")

    events: Mapped[list["AuditEvent"]] = relationship(
        back_populates="document", order_by="AuditEvent.id", cascade="all, delete-orphan"
    )

    __mapper_args__ = {"version_id_col": version}


class AuditAction(enum.StrEnum):
    UPLOADED = "uploaded"
    PROCESSED = "processed"
    CORRECTED = "corrected"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPORTED = "exported"


class ExportBatch(Base):
    """A set of approved invoices handed over to another system (e.g. accounting)."""

    __tablename__ = "export_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_utcnow)
    created_by: Mapped[str] = mapped_column(String(100))

    documents: Mapped[list[Document]] = relationship(
        back_populates="export_batch", order_by="Document.id"
    )


class AuditEvent(Base):
    """Append-only history of what happened to a document, by whom and when."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_utcnow)
    # Free-text reviewer name; there is no authentication yet, so it is not verified.
    actor: Mapped[str] = mapped_column(String(100))
    action: Mapped[AuditAction] = mapped_column(Enum(AuditAction, native_enum=False, length=32))
    from_status: Mapped[DocumentStatus | None] = mapped_column(
        Enum(DocumentStatus, native_enum=False, length=32), default=None
    )
    to_status: Mapped[DocumentStatus | None] = mapped_column(
        Enum(DocumentStatus, native_enum=False, length=32), default=None
    )
    details: Mapped[dict | None] = mapped_column(JSON, default=None)

    document: Mapped[Document] = relationship(back_populates="events")
