"""Processing pipeline: text extraction -> field extraction -> validation -> status."""

import logging
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.extractors import InvoiceExtractor, RuleBasedExtractor
from app.models import AuditAction, Document, DocumentStatus
from app.pdf_text import TextExtractionError, extract_pdf_text
from app.validation import Issue, Severity, has_errors, validate_invoice
from app.workflow import (
    ALLOWED_TRANSITIONS,
    SYSTEM_ACTOR,
    WorkflowError,
    check_version,
    record,
    transition,
)

logger = logging.getLogger(__name__)
MIN_TEXT_CHARS = 20


class ProcessingNotAllowedError(WorkflowError):
    pass


def default_extractor() -> InvoiceExtractor:
    return RuleBasedExtractor()


def process_document(
    document: Document,
    session: Session,
    upload_dir: Path,
    extractor: InvoiceExtractor | None = None,
    actor: str = SYSTEM_ACTOR,
    expected_version: int | None = None,
) -> Document:
    """Run the pipeline and store the result. Never raises for document problems:
    failures are recorded as issues and the document goes to human review.

    Re-processing replaces the current field values, including reviewer corrections.
    """
    check_version(document, expected_version)
    if DocumentStatus.PROCESSING not in ALLOWED_TRANSITIONS[document.status]:
        raise ProcessingNotAllowedError(
            f"Document is already {document.status.value}; it cannot be re-processed."
        )
    extractor = extractor or default_extractor()
    from_status = document.status
    transition(document, DocumentStatus.PROCESSING)
    session.commit()

    issues: list[Issue] = []
    text = ""
    extraction = None
    try:
        if document.content_type == "application/pdf":
            text = extract_pdf_text(upload_dir / document.stored_filename)
            if len(text.strip()) < MIN_TEXT_CHARS:
                issues.append(
                    _failure(
                        "no_text_layer",
                        "The PDF has no text layer (scanned document?). OCR is not available yet; "
                        "enter the values manually.",
                    )
                )
        else:
            issues.append(
                _failure(
                    "ocr_not_available",
                    "Images need OCR, which is not available yet; enter the values manually.",
                )
            )

        if not issues:
            result = extractor.extract(text)
            extraction = result.model_dump(mode="json")
            issues.extend(validate_invoice(result.fields))
    except TextExtractionError as exc:
        issues.append(_failure("text_extraction_failed", str(exc)))
    except Exception:
        logger.exception("Unexpected processing error for document %s", document.id)
        issues.append(_failure("processing_failed", "Unexpected processing error; see server log."))

    document.extracted_text = text or None
    document.extraction = extraction
    document.fields = extraction["fields"] if extraction else None
    document.issues = [issue.model_dump(mode="json") for issue in issues]
    document.processed_at = datetime.now(UTC)
    transition(
        document,
        DocumentStatus.NEEDS_REVIEW
        if extraction is None or has_errors(issues)
        else DocumentStatus.READY_FOR_REVIEW,
    )
    details = {
        "method": extraction["method"] if extraction else None,
        "issues": [issue.code for issue in issues],
    }
    if from_status != DocumentStatus.UPLOADED:
        details["reprocessed_from"] = from_status.value
    record(session, document, actor, AuditAction.PROCESSED, from_status, details)
    session.commit()
    return document


def _failure(code: str, message: str) -> Issue:
    return Issue(code=code, severity=Severity.ERROR, message=message)
