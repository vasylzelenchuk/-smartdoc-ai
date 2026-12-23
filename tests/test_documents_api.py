from tests.conftest import JPEG_BYTES, PDF_BYTES, PNG_BYTES


def upload(client, data, filename, content_type="application/octet-stream"):
    return client.post("/api/documents", files={"file": (filename, data, content_type)})


def test_upload_pdf_creates_document(client, data_dir):
    response = upload(client, PDF_BYTES, "invoice-001.pdf")
    assert response.status_code == 201
    body = response.json()
    assert body["original_filename"] == "invoice-001.pdf"
    assert body["content_type"] == "application/pdf"  # detected, not taken from the client
    assert body["size_bytes"] == len(PDF_BYTES)
    assert body["status"] == "needs_review"  # synthetic bytes have no text layer
    assert body["uploaded_at"].endswith(("+00:00", "Z"))  # timezone-aware UTC
    stored = list((data_dir / "uploads").iterdir())
    assert len(stored) == 1 and stored[0].read_bytes() == PDF_BYTES


def test_upload_images(client):
    assert upload(client, PNG_BYTES, "scan.png").json()["content_type"] == "image/png"
    assert upload(client, JPEG_BYTES, "photo.JPG").json()["content_type"] == "image/jpeg"


def test_list_and_get_documents(client):
    first = upload(client, PDF_BYTES, "a.pdf").json()
    second = upload(client, PNG_BYTES, "b.png").json()
    listed = client.get("/api/documents").json()
    assert [doc["id"] for doc in listed] == [second["id"], first["id"]]
    assert client.get(f"/api/documents/{first['id']}").json() == first


def test_get_unknown_document_returns_404(client):
    assert client.get("/api/documents/999").status_code == 404
    assert client.get("/api/documents/999/file").status_code == 404


def test_download_file_inline(client):
    doc = upload(client, PDF_BYTES, "invoice.pdf").json()
    response = client.get(f"/api/documents/{doc['id']}/file")
    assert response.status_code == 200
    assert response.content == PDF_BYTES
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("inline")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_duplicate_upload_is_rejected(client, data_dir):
    first = upload(client, PDF_BYTES, "invoice.pdf").json()
    response = upload(client, PDF_BYTES, "copy-of-invoice.pdf")
    assert response.status_code == 409
    assert f"#{first['id']}" in response.json()["detail"]
    assert len(list((data_dir / "uploads").iterdir())) == 1
    assert len(client.get("/api/documents").json()) == 1


def test_invalid_upload_is_rejected_without_record(client, data_dir):
    response = upload(client, b"MZ fake executable", "invoice.pdf", "application/pdf")
    assert response.status_code == 422
    assert "not a valid PDF" in response.json()["detail"]
    assert client.get("/api/documents").json() == []
    assert list((data_dir / "uploads").iterdir()) == []


def test_oversized_upload_is_rejected(client):
    response = upload(client, PDF_BYTES + b"0" * (1024 * 1024), "big.pdf")
    assert response.status_code == 422
    assert "too large" in response.json()["detail"]


def test_upload_without_file_is_rejected(client):
    assert client.post("/api/documents").status_code == 422
