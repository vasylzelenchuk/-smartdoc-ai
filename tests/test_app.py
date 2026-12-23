from app import __version__
from app.config import Settings


def test_health_returns_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": __version__,
        "environment": "test",
        "extractor": "rules",
    }


def test_index_page_renders(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "SmartDoc AI" in response.text
    assert 'action="/upload"' in response.text


def test_api_docs_available_outside_production(client):
    assert client.get("/docs").status_code == 200


def test_settings_read_from_environment(monkeypatch):
    monkeypatch.setenv("SMARTDOC_MAX_UPLOAD_MB", "25")
    assert Settings().max_upload_mb == 25
