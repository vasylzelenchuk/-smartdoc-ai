"""Server-rendered web UI."""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from app import __version__
from app.config import SettingsDep
from app.db import SessionDep
from app.invoice import FIELD_LABELS, ExtractionResult
from app.models import Document
from app.processing import ProcessingNotAllowedError, process_document
from app.services import intake_document, list_documents
from app.storage import UploadError
from app.validation import Issue

templates = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")
router = APIRouter(include_in_schema=False)


def _render_index(request, session, settings, *, error=None, status_code=200):
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "app_name": settings.app_name,
            "version": __version__,
            "documents": list_documents(session),
            "max_upload_mb": settings.max_upload_mb,
            "error": error,
        },
        status_code=status_code,
    )


@router.get("/", response_class=HTMLResponse)
def index(request: Request, session: SessionDep, settings: SettingsDep) -> HTMLResponse:
    return _render_index(request, session, settings)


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


@router.get("/documents/{document_id}", response_class=HTMLResponse)
def document_detail(
    request: Request, document_id: int, session: SessionDep, settings: SettingsDep
) -> HTMLResponse:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    extraction = (
        ExtractionResult.model_validate(document.extraction) if document.extraction else None
    )
    issues = [Issue.model_validate(item) for item in document.issues or []]
    field_issues: dict[str, list[Issue]] = {}
    for issue in issues:
        if issue.field:
            field_issues.setdefault(issue.field, []).append(issue)
    return templates.TemplateResponse(
        request,
        "document.html",
        {
            "app_name": settings.app_name,
            "version": __version__,
            "doc": document,
            "extraction": extraction,
            "issues": issues,
            "field_issues": field_issues,
            "field_labels": FIELD_LABELS,
        },
    )


@router.post("/documents/{document_id}/process")
def document_reprocess(document_id: int, session: SessionDep, settings: SettingsDep) -> Response:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found.")
    try:
        process_document(document, session, settings.upload_dir)
    except ProcessingNotAllowedError:
        pass  # The detail page shows the final status; nothing to re-run.
    return RedirectResponse(f"/documents/{document_id}", status_code=status.HTTP_303_SEE_OTHER)
