"""Application settings, read from environment variables (prefix SMARTDOC_)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SMARTDOC_", env_file=".env", extra="ignore")

    app_name: str = "SmartDoc AI"
    environment: Literal["development", "test", "production"] = "development"
    data_dir: Path = Path("./data")
    max_upload_mb: int = Field(default=10, gt=0, le=100)
    # Empty means: SQLite file inside data_dir.
    database_url: str = ""
    # "rules": local, deterministic extraction (default).
    # "claude": send the document to the Claude API (needs credentials; data leaves the machine).
    extractor: Literal["rules", "claude"] = "rules"
    claude_model: str = "claude-opus-5-6"
    claude_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    claude_timeout_seconds: float = Field(default=90, gt=0, le=600)

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def resolved_database_url(self) -> str:
        return self.database_url or f"sqlite:///{(self.data_dir / 'smartdoc.db').resolve()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()


SettingsDep = Annotated[Settings, Depends(get_settings)]
