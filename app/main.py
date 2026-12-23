"""FastAPI application entry point."""

from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app import __version__
from app.config import Settings, get_settings

SettingsDep = Annotated[Settings, Depends(get_settings)]

TEMPLATES_DIR = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=TEMPLATES_DIR)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        # Interactive API docs only outside production.
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None,
    )

    @app.get("/health", tags=["system"])
    def health(settings: SettingsDep) -> dict[str, str]:
        """Liveness check for monitoring and deployment."""
        return {"status": "ok", "version": __version__, "environment": settings.environment}

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def index(request: Request, settings: SettingsDep) -> HTMLResponse:
        return templates.TemplateResponse(
            request, "index.html", {"app_name": settings.app_name, "version": __version__}
        )

    return app


app = create_app()
