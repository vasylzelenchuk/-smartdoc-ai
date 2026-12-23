from tests.conftest import PDF_BYTES


def test_index_shows_empty_state(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "No documents yet" in response.text


def test_upload_form_redirects_and_lists_document(client):
    response = client.post(
        "/upload",
        files={"file": ("Rechnung-42.pdf", PDF_BYTES, "application/pdf")},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/?uploaded=1"

    page = client.get(response.headers["location"])
    assert "Document #1 uploaded." in page.text
    assert "Rechnung-42.pdf" in page.text
    assert "Uploaded" in page.text


def test_upload_form_shows_error(client):
    response = client.post("/upload", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert response.status_code == 400
    assert "Unsupported file type" in response.text


def test_filenames_are_html_escaped(client):
    client.post(
        "/upload",
        files={"file": ("<img src=x onerror=alert(1)>.pdf", PDF_BYTES, "application/pdf")},
    )
    page = client.get("/").text
    assert "<img src=x" not in page
    assert "&lt;img src=x onerror=alert(1)&gt;.pdf" in page
