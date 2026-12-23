from tests.conftest import PDF_BYTES


def test_index_shows_empty_state(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "No documents." in response.text


def test_upload_form_redirects_and_lists_document(client):
    response = client.post(
        "/upload",
        files={"file": ("Rechnung-42.pdf", PDF_BYTES, "application/pdf")},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/documents/1"

    detail = client.get(response.headers["location"])
    assert detail.status_code == 200
    assert "Rechnung-42.pdf" in detail.text
    assert 'src="/api/documents/1/file#' in detail.text

    index = client.get("/")
    assert 'href="/documents/1">Rechnung-42.pdf</a>' in index.text
    assert "Needs review" in index.text


def test_detail_page_shows_fields_issues_and_sources(client):
    from tests.test_processing import upload_sample

    doc_id = upload_sample(client, "rechnung-fehler-summe.pdf").json()["id"]
    page = client.get(f"/documents/{doc_id}").text
    assert "Saxonia IT-Service UG" in page
    assert "SIT-77-2026" in page
    assert "but gross amount is 307.50" in page
    assert "totals mismatch" in page
    assert "Re-run extraction" in page


def test_detail_page_reprocess_and_404(client):
    from tests.test_processing import upload_sample

    doc_id = upload_sample(client, "invoice-ok-uk.pdf").json()["id"]
    response = client.post(
        f"/documents/{doc_id}/process", data={"reviewer": "Anna"}, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == f"/documents/{doc_id}?notice=reprocessed"
    assert client.get("/documents/999").status_code == 404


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


def test_german_display_filters():
    from datetime import UTC, date, datetime

    from app.routers.web import de_date, de_number

    assert de_number("1190.00") == "1.190,00"
    assert de_number("-5") == "-5,00"
    assert de_number(None) == ""
    assert de_date("2026-12-01") == "01.12.2026"
    assert de_date(date(2026, 1, 5)) == "05.01.2026"
    assert de_date(datetime(2026, 12, 23, 9, 5, tzinfo=UTC)) == "23.12.2026 09:05"
    assert de_date(None) == ""


def test_decision_stamp_on_final_documents(client):
    from tests.test_processing import upload_sample

    doc = upload_sample(client, "rechnung-ok-buerobedarf.pdf").json()
    response = client.post(
        f"/documents/{doc['id']}/approve",
        data={"reviewer": "Anna Müller", "version": str(doc["version"])},
        follow_redirects=False,
    )
    page = client.get(response.headers["location"]).text
    assert 'class="stamp approved fresh"' in page  # animated once, right after the decision
    assert "Freigegeben" in page and "Approved by Anna Müller" in page
    assert 'class="stamp approved"' in client.get(f"/documents/{doc['id']}").text


def test_static_stylesheet_is_served(client):
    response = client.get("/static/app.css")
    assert response.status_code == 200 and "--stamp" in response.text
