"""Review workflow: status transitions, corrections, approval and rejection.

All rules are enforced here on the server, whatever client (web page or API) calls them.
Every change is recorded as an AuditEvent.
"""

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.extractors import parse_amount, parse_date
from app.invoice import FIELD_LABELS, InvoiceFields
from app.models import AuditAction, AuditEvent, Document, DocumentStatus
from app.validation import Issue, has_errors, validate_invoice

S = DocumentStatus
ALLOWED_TRANSITIONS: dict[DocumentStatus, set[DocumentStatus]] = {
    S.UPLOADED: {S.PROCESSING},
    # PROCESSING -> PROCESSING allows recovery if the server stopped mid-processing.
    S.PROCESSING: {S.PROCESSING, S.NEEDS_REVIEW, S.READY_FOR_REVIEW},
    S.NEEDS_REVIEW: {S.NEEDS_REVIEW, S.READY_FOR_REVIEW, S.PROCESSING, S.REJECTED},
    S.READY_FOR_REVIEW: {S.NEEDS_REVIEW, S.READY_FOR_REVIEW, S.PROCESSING, S.APPROVED, S.REJECTED},
    S.APPROVED: set(),
    S.REJECTED: set(),
}
REVIEWABLE = {S.NEEDS_REVIEW, S.READY_FOR_REVIEW}
SYSTEM_ACTOR = "system"
MAX_REASON_LENGTH = 500


class WorkflowError(Exception):
    """The action is not allowed in the document's current state (HTTP 409)."""


class VersionConflictError(WorkflowError):
    def __init__(self) -> None:
        super().__init__(
            "The document was changed by someone else in the meantime. "
            "Reload it and apply your change again."
        )


class InvalidInputError(ValueError):
    """User input is invalid (HTTP 422). `errors` maps field names to messages."""

    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__("; ".join(f"{FIELD_LABELS.get(k, k)}: {v}" for k, v in errors.items()))


# --- helpers ---------------------------------------------------------------------


def transition(document: Document, target: DocumentStatus) -> None:
    if target not in ALLOWED_TRANSITIONS[document.status]:
        raise WorkflowError(
            f"A document in status '{document.status.value}' cannot move to '{target.value}'."
        )
    document.status = target


def record(
    session: Session,
    document: Document,
    actor: str,
    action: AuditAction,
    from_status: DocumentStatus | None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        document=document,
        actor=actor,
        action=action,
        from_status=from_status,
        to_status=document.status,
        details=details,
    )
    session.add(event)
    return event


def clean_actor(raw: str | None) -> str:
    actor = " ".join((raw or "").split())
    if not actor:
        raise InvalidInputError({"reviewer": "Enter your name."})
    if len(actor) > 100:
        raise InvalidInputError({"reviewer": "Name is too long (max. 100 characters)."})
    if actor.lower() == SYSTEM_ACTOR:
        raise InvalidInputError({"reviewer": f"'{SYSTEM_ACTOR}' is reserved."})
    return actor


def check_version(document: Document, expected_version: int | None) -> None:
    if expected_version is not None and expected_version != document.version:
        raise VersionConflictError()


def current_fields(document: Document) -> InvoiceFields:
    return InvoiceFields.model_validate(document.fields or {})


def _status_for(issues: list[Issue]) -> DocumentStatus:
    return S.NEEDS_REVIEW if has_errors(issues) else S.READY_FOR_REVIEW


def _require_reviewable(document: Document, action: str) -> None:
    if document.status not in REVIEWABLE:
        raise WorkflowError(f"Cannot {action} a document in status '{document.status.value}'.")


# --- form input parsing ----------------------------------------------------------

_DATE_FIELDS = {"invoice_date", "due_date"}
_AMOUNT_FIELDS = {"net_amount", "tax_rate", "tax_amount", "gross_amount"}


def parse_form_fields(raw: dict[str, str]) -> dict[str, Any]:
    """Parse text inputs from the review form. Empty input clears a field.

    Amounts accept German (1.190,00) and English (1,190.00) formats.
    """
    values: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for name in FIELD_LABELS:
        if name not in raw:
            continue
        text = " ".join(raw[name].split())
        if not text:
            values[name] = None
        elif name in _DATE_FIELDS:
            parsed_date: date | None
            try:
                parsed_date = date.fromisoformat(text)
            except ValueError:
                parsed_date = parse_date(text)
            if parsed_date is None:
                errors[name] = "Enter a valid date (YYYY-MM-DD or DD.MM.YYYY)."
            values[name] = parsed_date
        elif name in _AMOUNT_FIELDS:
            amount: Decimal | None = parse_amount(text.replace("€", "").strip())
            if amount is None:
                errors[name] = "Enter a number, e.g. 1190.00 or 1.190,00."
            values[name] = amount
        elif name == "currency":
            values[name] = text.upper()
        else:
            values[name] = text
    if errors:
        raise InvalidInputError(errors)
    return values


# --- actions ---------------------------------------------------------------------


def correct_fields(
    session: Session,
    document: Document,
    updates: dict[str, Any],
    actor: str,
    expected_version: int | None,
) -> Document:
    """Apply reviewer corrections, re-validate and recompute the status."""
    actor = clean_actor(actor)
    check_version(document, expected_version)
    _require_reviewable(document, "correct")
    unknown = set(updates) - set(FIELD_LABELS)
    if unknown:
        raise InvalidInputError({name: "Unknown field." for name in sorted(unknown)})

    old = current_fields(document)
    try:
        new = InvoiceFields.model_validate(old.model_dump() | updates)
    except ValidationError as exc:
        raise InvalidInputError(
            {str(err["loc"][0]): err["msg"] for err in exc.errors() if err["loc"]}
        ) from exc

    old_json, new_json = old.model_dump(mode="json"), new.model_dump(mode="json")
    changes = [
        {"field": name, "old": old_json[name], "new": new_json[name]}
        for name in FIELD_LABELS
        if old_json[name] != new_json[name]
    ]
    if not changes:
        return document

    issues = validate_invoice(new)
    from_status = document.status
    transition(document, _status_for(issues))
    document.fields = new_json
    document.issues = [issue.model_dump(mode="json") for issue in issues]
    record(session, document, actor, AuditAction.CORRECTED, from_status, {"changes": changes})
    session.commit()
    return document


def approve(
    session: Session,
    document: Document,
    actor: str,
    expected_version: int | None,
    comment: str | None = None,
) -> Document:
    actor = clean_actor(actor)
    check_version(document, expected_version)
    if document.status != S.READY_FOR_REVIEW:
        if document.status == S.NEEDS_REVIEW:
            raise WorkflowError("Fix all validation errors before approving.")
        raise WorkflowError(f"Cannot approve a document in status '{document.status.value}'.")
    # Re-check against the stored values rather than trusting the stored status.
    if has_errors(validate_invoice(current_fields(document))):
        raise WorkflowError("Fix all validation errors before approving.")
    from_status = document.status
    transition(document, S.APPROVED)
    details = (
        {"comment": comment.strip()[:MAX_REASON_LENGTH]} if comment and comment.strip() else None
    )
    record(session, document, actor, AuditAction.APPROVED, from_status, details)
    session.commit()
    return document


def reject(
    session: Session,
    document: Document,
    actor: str,
    expected_version: int | None,
    reason: str,
) -> Document:
    actor = clean_actor(actor)
    reason = (reason or "").strip()
    if not reason:
        raise InvalidInputError({"reason": "Enter a reason for the rejection."})
    if len(reason) > MAX_REASON_LENGTH:
        raise InvalidInputError({"reason": f"Reason is too long (max. {MAX_REASON_LENGTH})."})
    check_version(document, expected_version)
    _require_reviewable(document, "reject")
    from_status = document.status
    transition(document, S.REJECTED)
    record(session, document, actor, AuditAction.REJECTED, from_status, {"reason": reason})
    session.commit()
    return document
