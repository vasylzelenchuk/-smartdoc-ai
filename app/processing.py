"""Processing pipeline: text extraction -> field extraction -> validation -> status."""

import logging
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.extractors import (
    ExtractionError,
    ExtractionInput,
    InvoiceExtractor,
    RuleBasedExtractor,
)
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
    """The extractor chosen in settings (SMARTDOC_EXTRACTOR=rules|claude)."""
    settings = get_settings()
    if settings.extractor == "claude":
        return _claude_extractor(
            settings.claude_model, settings.claude_effort, settings.claude_timeout_seconds
        )
    return RuleBasedExtractor()


@lru_cache
def _claude_extractor(model: str, effort: str, timeout: float) -> InvoiceExtractor:
    from app.llm_extractor import ClaudeExtractor  # SDK only needed when enabled

    return ClaudeExtractor(model=model, effort=effort, timeout=timeout)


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

    path = upload_dir / document.stored_filename
    is_pdf = document.content_type == "application/pdf"
    issues: list[Issue] = []
    text = ""
    extraction = None
    try:
        if is_pdf:
            try:
                text = extract_pdf_text(path)
            except TextExtractionError as exc:
                if not extractor.reads_files:
                    raise
                logger.info(
                    "No text layer for document %s (%s); the extractor reads the file",
                    document.id,
                    exc,
                )
        has_text = len(text.strip()) >= MIN_TEXT_CHARS
        source = ExtractionInput(text=text, file_path=path, content_type=document.content_type)

        result = None
        if extractor.reads_files:
            try:
                result = extractor.extract(source)
            except ExtractionError as exc:
                if has_text:
                    # Keep the document moving: fall back to the local rules.
                    issues.append(
                        Issue(
                            code="ai_extraction_failed",
                            severity=Severity.WARNING,
                            message=f"{exc} The values were read with the built-in rules instead.",
                        )
                    )
                    result = RuleBasedExtractor().extract(source)
                else:
                    issues.append(
                        _failure("ai_extraction_failed", f"{exc} Enter the values manually.")
                    )
        elif has_text:
            result = extractor.extract(source)
        elif is_pdf:
            issues.append(
                _failure(
                    "no_text_layer",
                    "The PDF has no text layer (scanned document?). The built-in rules cannot "
                    "read it; enter the values manually or enable the Claude extractor.",
                )
            )
        else:
            issues.append(
                _failure(
                    "ocr_not_available",
                    "The built-in rules cannot read images; enter the values manually or enable "
                    "the Claude extractor.",
                )
            )

        if result is not None:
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
