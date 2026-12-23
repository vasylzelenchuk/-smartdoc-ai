"""API response schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.invoice import ExtractionResult
from app.models import DocumentStatus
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


class DocumentDetailOut(DocumentOut):
    processed_at: datetime | None
    extraction: ExtractionResult | None
    issues: list[Issue] | None
    extracted_text: str | None
