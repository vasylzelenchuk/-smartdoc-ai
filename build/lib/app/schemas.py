"""API request and response schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.invoice import ExtractionResult, InvoiceFields
from app.models import AuditAction, DocumentStatus
from app.validation import Issue


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    content_type: str
    size_bytes: int
    sha256: str
    status: DocumentStatus
    uploaded_at: datetime
    version: int


class DocumentDetailOut(DocumentOut):
    processed_at: datetime | None
    fields: InvoiceFields | None = Field(description="Current values, including corrections.")
    extraction: ExtractionResult | None = Field(description="Original extractor output.")
    issues: list[Issue] | None
    extracted_text: str | None


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    at: datetime
    actor: str
    action: AuditAction
    from_status: DocumentStatus | None
    to_status: DocumentStatus | None
    details: dict[str, Any] | None


class ReviewerAction(BaseModel):
    reviewer: str = Field(min_length=1, max_length=100, description="Reviewer name (not verified).")
    version: int = Field(description="Document version the client saw (optimistic locking).")


class InvoiceFieldsPatch(InvoiceFields):
    """Only the fields present in the request are changed; null clears a field."""

    model_config = ConfigDict(extra="forbid")


class CorrectionIn(ReviewerAction):
    fields: InvoiceFieldsPatch


class ApproveIn(ReviewerAction):
    comment: str | None = Field(default=None, max_length=500)


class RejectIn(ReviewerAction):
    reason: str = Field(min_length=1, max_length=500)


class ReprocessIn(BaseModel):
    reviewer: str | None = Field(default=None, max_length=100)
    version: int | None = None
