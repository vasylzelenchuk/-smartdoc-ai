"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker

from app import __version__
from app.config import SettingsDep, get_settings
from app.db import make_engine, run_migrations
from app.routers import documents, exports, web


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        engine = make_engine(settings.resolved_database_url)
        run_migrations(engine)
        app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
        yield
        engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
        # Interactive API docs only outside production.
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None,
    )

    @app.get("/health", tags=["system"])
    def health(settings: SettingsDep) -> dict[str, str]:
        """Liveness check for monitoring and deployment."""
        return {
            "status": "ok",
            "version": __version__,
            "environment": settings.environment,
            "extractor": settings.extractor,
        }

    app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
    app.include_router(documents.router)
    app.include_router(exports.router)
    app.include_router(web.router)
    return app


app = create_app()
