"""Application settings, read from environment variables (prefix SMARTDOC_)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SMARTDOC_", env_file=".env", extra="ignore")

    app_name: str = "SmartDoc AI"
    environment: Literal["development", "test", "production"] = "development"
    data_dir: Path = Path("./data")
    max_upload_mb: int = Field(default=10, gt=0, le=100)


@lru_cache
def get_settings() -> Settings:
    return Settings()
