"""Processing pipeline: text extraction -> field extraction -> validation -> status."""

import logging
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.extractors import InvoiceExtractor, RuleBasedExtractor
from app.models import Document, DocumentStatus
from app.pdf_text import TextExtractionError, extract_pdf_text
from app.validation import Issue, Severity, has_errors, validate_invoice

logger = logging.getLogger(__name__)
MIN_TEXT_CHARS = 20
# Statuses after which automatic re-processing would overwrite human decisions (Phase 4).
FINAL_STATUSES = {DocumentStatus.APPROVED, DocumentStatus.REJECTED}


class ProcessingNotAllowedError(RuntimeError):
    pass


def default_extractor() -> InvoiceExtractor:
    return RuleBasedExtractor()


def process_document(
    document: Document,
    session: Session,
    upload_dir: Path,
    extractor: InvoiceExtractor | None = None,
) -> Document:
    """Run the pipeline and store the result. Never raises for document problems:
    failures are recorded as issues and the document goes to human review."""
    if document.status in FINAL_STATUSES:
        raise ProcessingNotAllowedError(
            f"Document is already {document.status.value}; it cannot be re-processed."
        )
    extractor = extractor or default_extractor()
    document.status = DocumentStatus.PROCESSING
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
    document.issues = [issue.model_dump(mode="json") for issue in issues]
    document.processed_at = datetime.now(UTC)
    document.status = (
        DocumentStatus.NEEDS_REVIEW
        if extraction is None or has_errors(issues)
        else DocumentStatus.READY_FOR_REVIEW
    )
    session.commit()
    return document


def _failure(code: str, message: str) -> Issue:
    return Issue(code=code, severity=Severity.ERROR, message=message)
