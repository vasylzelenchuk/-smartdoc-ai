"""Server-rendered web UI."""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote, unquote

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from app import __version__
from app.config import SettingsDep
from app.db import SessionDep
from app.exports import count_pending, create_batch, list_batches
from app.invoice import FIELD_LABELS, ExtractionResult
from app.models import AuditAction, Document, DocumentStatus
from app.processing import process_document
from app.services import intake_document, list_documents, status_counts
from app.storage import UploadError
from app.validation import Issue
from app.workflow import (
    REVIEWABLE,
    InvalidInputError,
    WorkflowError,
    approve,
    clean_actor,
    correct_fields,
    current_fields,
    parse_form_fields,
    reject,
)

templates = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")
router = APIRouter(include_in_schema=False)


# --- German display formats (the office works with 1.190,00 and 01.12.2026) -------


def de_number(value) -> str:
    if value is None or value == "":
        return ""
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return str(value)
    return f"{number:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def de_date(value) -> str:
    if not value:
        return ""
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value)
        except ValueError:
            return value
    if isinstance(value, datetime):
        return value.strftime("%d.%m.%Y %H:%M")
    return value.strftime("%d.%m.%Y")


def status_label(status: DocumentStatus) -> str:
    return status.value.replace("_", " ").capitalize()


templates.env.filters.update(de_number=de_number, de_date=de_date, status_label=status_label)

REVIEWER_COOKIE = "smartdoc_reviewer"
# Notices are chosen by key, so query parameters never inject text into the page.
NOTICES = {
    "saved": "Corrections saved and re-validated.",
    "unchanged": "No changes to save.",
    "approved": "Document approved.",
    "rejected": "Document rejected.",
    "reprocessed": "Extraction re-run; previous values were replaced.",
    "exported": "Export batch created.",
}
STATUS_ORDER = [
    DocumentStatus.NEEDS_REVIEW,
    DocumentStatus.READY_FOR_REVIEW,
    DocumentStatus.APPROVED,
    DocumentStatus.REJECTED,
    DocumentStatus.PROCESSING,
    DocumentStatus.UPLOADED,
]


async def form_data(request: Request) -> dict[str, str]:
    form = await request.form()
    return {key: value for key, value in form.items() if isinstance(value, str)}


FormDep = Annotated[dict[str, str], Depends(form_data)]


def _base_context(settings, nav: str = "documents") -> dict[str, Any]:
    return {"app_name": settings.app_name, "version": __version__, "nav": nav}


def _reviewer_from_cookie(request: Request) -> str:
    return unquote(request.cookies.get(REVIEWER_COOKIE, ""))[:100]


def _get_or_404(session, document_id: int) -> Document:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    return document


def _redirect(document_id: int, notice: str, reviewer: str | None = None) -> Response:
    response = RedirectResponse(
        f"/documents/{document_id}?notice={notice}", status_code=status.HTTP_303_SEE_OTHER
    )
    if reviewer:
        response.set_cookie(
            REVIEWER_COOKIE, quote(reviewer), max_age=60 * 60 * 24 * 365, samesite="lax"
        )
    return response


def _parse_version(form: dict[str, str]) -> int | None:
    try:
        return int(form.get("version", ""))
    except ValueError:
        return None


# --- pages -----------------------------------------------------------------------


def _render_index(request, session, settings, *, status_filter=None, error=None, status_code=200):
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            **_base_context(settings),
            "documents": list_documents(session, status_filter),
            "counts": status_counts(session),
            "status_order": STATUS_ORDER,
            "status_filter": status_filter,
            "pending_export": count_pending(session),
            "max_upload_mb": settings.max_upload_mb,
            "error": error,
        },
        status_code=status_code,
    )


@router.get("/", response_class=HTMLResponse)
def index(
    request: Request, session: SessionDep, settings: SettingsDep, status: str | None = None
) -> HTMLResponse:
    try:
        status_filter = DocumentStatus(status) if status else None
    except ValueError:
        status_filter = None
    return _render_index(request, session, settings, status_filter=status_filter)


@router.post("/upload")
def upload(
    request: Request, file: UploadFile, session: SessionDep, settings: SettingsDep
) -> Response:
    try:
        document = intake_document(file, session, settings)
    except UploadError as exc:
        return _render_index(
            request, session, settings, error=str(exc), status_code=status.HTTP_400_BAD_REQUEST
        )
    # Post/Redirect/Get, so refreshing the page does not re-submit the upload.
    return RedirectResponse(f"/documents/{document.id}", status_code=status.HTTP_303_SEE_OTHER)


AMOUNT_FIELDS = ("net_amount", "tax_rate", "tax_amount", "gross_amount")


def _field_display_values(document: Document) -> dict[str, str]:
    """Form values: amounts in German format (the parser accepts both formats back)."""
    data = current_fields(document).model_dump(mode="json")
    return {
        name: ""
        if data[name] is None
        else de_number(data[name])
        if name in AMOUNT_FIELDS
        else str(data[name])
        for name in FIELD_LABELS
    }


def _decision(document: Document):
    """The approval or rejection event, if the document has a final decision."""
    for event in reversed(document.events):
        if event.action in (AuditAction.APPROVED, AuditAction.REJECTED):
            return event
    return None


def _render_detail(
    request: Request,
    session,
    settings,
    document: Document,
    *,
    notice: str | None = None,
    error: str | None = None,
    errors: dict[str, str] | None = None,
    form: dict[str, str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    extraction = (
        ExtractionResult.model_validate(document.extraction) if document.extraction else None
    )
    issues = [Issue.model_validate(item) for item in document.issues or []]
    field_issues: dict[str, list[Issue]] = {}
    for issue in issues:
        if issue.field:
            field_issues.setdefault(issue.field, []).append(issue)
    values = _field_display_values(document)
    if form:  # re-display what the user submitted after an error
        values.update({name: form[name] for name in FIELD_LABELS if name in form})
    form = form or {}
    return templates.TemplateResponse(
        request,
        "document.html",
        {
            **_base_context(settings),
            "doc": document,
            "extraction": extraction,
            "issues": issues,
            "field_issues": field_issues,
            "field_labels": FIELD_LABELS,
            "values": values,
            "editable": document.status in REVIEWABLE,
            "can_reprocess": document.status
            not in {DocumentStatus.APPROVED, DocumentStatus.REJECTED},
            "reviewer": form.get("reviewer") or _reviewer_from_cookie(request),
            "reason": form.get("reason", ""),
            "comment": form.get("comment", ""),
            "notice": NOTICES.get(notice or ""),
            "error": error,
            "errors": errors or {},
            "events": document.events,
            "decision": _decision(document),
            "fresh_decision": notice in ("approved", "rejected"),
        },
        status_code=status_code,
    )


@router.get("/documents/{document_id}", response_class=HTMLResponse)
def document_detail(
    request: Request,
    document_id: int,
    session: SessionDep,
    settings: SettingsDep,
    notice: str | None = None,
) -> HTMLResponse:
    return _render_detail(
        request, session, settings, _get_or_404(session, document_id), notice=notice
    )


def _handle(request, session, settings, document, form, action, notice) -> Response:
    """Run a review action; on failure re-render the page with the user's input kept."""
    try:
        result_notice = action() or notice
    except InvalidInputError as exc:
        session.rollback()
        return _render_detail(
            request,
            session,
            settings,
            document,
            error="Please correct the highlighted input.",
            errors=exc.errors,
            form=form,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    except WorkflowError as exc:
        session.rollback()
        return _render_detail(
            request,
            session,
            settings,
            document,
            error=str(exc),
            form=form,
            status_code=status.HTTP_409_CONFLICT,
        )
    return _redirect(document.id, result_notice, " ".join(form.get("reviewer", "").split()))


@router.post("/documents/{document_id}/fields")
def document_save_fields(
    request: Request, document_id: int, form: FormDep, session: SessionDep, settings: SettingsDep
) -> Response:
    document = _get_or_404(session, document_id)

    def action():
        before = document.version
        correct_fields(
            session,
            document,
            parse_form_fields(form),
            form.get("reviewer", ""),
            _parse_version(form),
        )
        return "saved" if document.version != before else "unchanged"

    return _handle(request, session, settings, document, form, action, "saved")


def _unsaved_changes(document: Document, form: dict[str, str]) -> bool:
    """True if the submitted field values differ from the stored ones."""
    submitted = parse_form_fields({k: v for k, v in form.items() if k in FIELD_LABELS})
    stored = current_fields(document).model_dump()
    return any(stored[name] != value for name, value in submitted.items())


@router.post("/documents/{document_id}/approve")
def document_approve(
    request: Request, document_id: int, form: FormDep, session: SessionDep, settings: SettingsDep
) -> Response:
    document = _get_or_404(session, document_id)

    def action():
        if _unsaved_changes(document, form):
            raise WorkflowError("You have unsaved corrections. Save them before approving.")
        approve(
            session, document, form.get("reviewer", ""), _parse_version(form), form.get("comment")
        )

    return _handle(request, session, settings, document, form, action, "approved")


@router.post("/documents/{document_id}/reject")
def document_reject(
    request: Request, document_id: int, form: FormDep, session: SessionDep, settings: SettingsDep
) -> Response:
    document = _get_or_404(session, document_id)

    def action():
        reject(
            session,
            document,
            form.get("reviewer", ""),
            _parse_version(form),
            form.get("reason", ""),
        )

    return _handle(request, session, settings, document, form, action, "rejected")


@router.post("/documents/{document_id}/process")
def document_reprocess(
    request: Request, document_id: int, form: FormDep, session: SessionDep, settings: SettingsDep
) -> Response:
    document = _get_or_404(session, document_id)

    def action():
        actor = clean_actor(form.get("reviewer", ""))
        process_document(
            document,
            session,
            settings.upload_dir,
            actor=actor,
            expected_version=_parse_version(form),
        )

    return _handle(request, session, settings, document, form, action, "reprocessed")


# --- exports ---------------------------------------------------------------------


def _render_exports(
    request, session, settings, *, notice=None, error=None, reviewer=None, status_code=200
):
    return templates.TemplateResponse(
        request,
        "exports.html",
        {
            **_base_context(settings, nav="exports"),
            "pending": count_pending(session),
            "batches": list_batches(session),
            "reviewer": reviewer if reviewer is not None else _reviewer_from_cookie(request),
            "notice": NOTICES.get(notice or ""),
            "error": error,
        },
        status_code=status_code,
    )


@router.get("/exports", response_class=HTMLResponse)
def exports_page(
    request: Request, session: SessionDep, settings: SettingsDep, notice: str | None = None
) -> HTMLResponse:
    return _render_exports(request, session, settings, notice=notice)


@router.post("/exports")
def exports_create(
    request: Request, form: FormDep, session: SessionDep, settings: SettingsDep
) -> Response:
    reviewer = form.get("reviewer", "")
    try:
        create_batch(session, reviewer)
    except InvalidInputError as exc:
        session.rollback()
        return _render_exports(
            request,
            session,
            settings,
            error=exc.errors.get("reviewer", str(exc)),
            reviewer=reviewer,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    except WorkflowError as exc:
        session.rollback()
        return _render_exports(
            request,
            session,
            settings,
            error=str(exc),
            reviewer=reviewer,
            status_code=status.HTTP_409_CONFLICT,
        )
    response = RedirectResponse("/exports?notice=exported", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        REVIEWER_COOKIE,
        quote(" ".join(reviewer.split())),
        max_age=60 * 60 * 24 * 365,
        samesite="lax",
    )
    return response
