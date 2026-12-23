"""FastAPI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from app import __version__
from app.config import SettingsDep, get_settings
from app.db import Base, make_engine
from app.routers import documents, web


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        engine = make_engine(settings.resolved_database_url)
        # Schema is created directly for the MVP; switch to Alembic migrations
        # before the schema has to evolve with existing data.
        Base.metadata.create_all(engine)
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
        return {"status": "ok", "version": __version__, "environment": settings.environment}

    app.include_router(documents.router)
    app.include_router(web.router)
    return app


app = create_app()
