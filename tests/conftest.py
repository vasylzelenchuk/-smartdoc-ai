import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app

PDF_BYTES = b"%PDF-1.4\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 32


@pytest.fixture
def data_dir(tmp_path):
    return tmp_path / "data"


@pytest.fixture
def client(monkeypatch, data_dir):
    monkeypatch.setenv("SMARTDOC_ENVIRONMENT", "test")
    monkeypatch.setenv("SMARTDOC_DATA_DIR", str(data_dir))
    monkeypatch.setenv("SMARTDOC_MAX_UPLOAD_MB", "1")
    monkeypatch.delenv("SMARTDOC_DATABASE_URL", raising=False)
    # Never call the real Claude API from tests, even if .env enables it.
    monkeypatch.setenv("SMARTDOC_EXTRACTOR", "rules")
    get_settings.cache_clear()
    with TestClient(create_app()) as test_client:
        yield test_client
    get_settings.cache_clear()
