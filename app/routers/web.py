"""Server-rendered web UI."""

from pathlib import Path

from fastapi import APIRouter, Request, UploadFile, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from app import __version__
from app.config import SettingsDep
from app.db import SessionDep
from app.services import intake_document, list_documents
from app.storage import UploadError

templates = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")
router = APIRouter(include_in_schema=False)


def _render_index(request, session, settings, *, error=None, uploaded_id=None, status_code=200):
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "app_name": settings.app_name,
            "version": __version__,
            "documents": list_documents(session),
            "max_upload_mb": settings.max_upload_mb,
            "error": error,
            "uploaded_id": uploaded_id,
        },
        status_code=status_code,
    )


@router.get("/", response_class=HTMLResponse)
def index(
    request: Request, session: SessionDep, settings: SettingsDep, uploaded: int | None = None
) -> HTMLResponse:
    return _render_index(request, session, settings, uploaded_id=uploaded)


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
    return RedirectResponse(f"/?uploaded={document.id}", status_code=status.HTTP_303_SEE_OTHER)
