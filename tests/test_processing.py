"""End-to-end processing of the synthetic sample invoices through the API."""

from pathlib import Path

import pytest

from tests.conftest import PDF_BYTES, PNG_BYTES

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def upload_sample(client, name):
    with (SAMPLES / name).open("rb") as handle:
        return client.post("/api/documents", files={"file": (name, handle, "application/pdf")})


@pytest.mark.parametrize(
    ("name", "status", "issue_codes"),
    [
        ("rechnung-ok-buerobedarf.pdf", "ready_for_review", []),
        ("invoice-ok-uk.pdf", "ready_for_review", []),
        ("rechnung-fehler-summe.pdf", "needs_review", ["totals_mismatch"]),
        ("rechnung-ohne-nummer.pdf", "needs_review", ["missing_field"]),
    ],
)
def test_sample_invoices(client, name, status, issue_codes):
    response = upload_sample(client, name)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == status
    assert [issue["code"] for issue in body["issues"]] == issue_codes
    assert body["extraction"]["method"] == "rule_based_v1"
    assert body["processed_at"] is not None
    assert body["extracted_text"]


def test_ok_sample_values(client):
    extraction = upload_sample(client, "rechnung-ok-buerobedarf.pdf").json()["extraction"]
    assert extraction["sources"]["invoice_number"] == "Rechnungsnummer: RE-2026-0412"
    fields = extraction["fields"]
    assert fields == {
        "supplier_name": "Elbtal Bürobedarf GmbH",
        "invoice_number": "RE-2026-0412",
        "invoice_date": "2026-12-01",
        "due_date": "2026-12-31",
        "net_amount": "1000.00",
        "tax_rate": "19.00",
        "tax_amount": "190.00",
        "gross_amount": "1190.00",
        "currency": "EUR",
    }


def test_pdf_without_text_needs_review(client):
    body = client.post("/api/documents", files={"file": ("scan.pdf", PDF_BYTES)}).json()
    assert body["status"] == "needs_review"
    assert body["extraction"] is None
    assert body["issues"][0]["code"] in {"no_text_layer", "text_extraction_failed"}


def test_image_needs_manual_entry(client):
    body = client.post("/api/documents", files={"file": ("scan.png", PNG_BYTES)}).json()
    assert body["status"] == "needs_review"
    assert [issue["code"] for issue in body["issues"]] == ["ocr_not_available"]


def test_reprocess_endpoint(client):
    doc = upload_sample(client, "rechnung-ok-buerobedarf.pdf").json()
    response = client.post(f"/api/documents/{doc['id']}/process")
    assert response.status_code == 200
    assert response.json()["status"] == "ready_for_review"
    assert client.post("/api/documents/999/process").status_code == 404


def test_reprocess_refused_for_final_status(client):
    from app.models import Document, DocumentStatus

    doc_id = upload_sample(client, "rechnung-ok-buerobedarf.pdf").json()["id"]
    with client.app.state.session_factory() as session:
        session.get(Document, doc_id).status = DocumentStatus.APPROVED
        session.commit()
    assert client.post(f"/api/documents/{doc_id}/process").status_code == 409


def test_unexpected_extractor_error_is_recorded(client, monkeypatch):
    class Broken:
        name = "broken"
        reads_files = False

        def extract(self, source):
            raise RuntimeError("boom")

    monkeypatch.setattr("app.processing.default_extractor", lambda: Broken())
    body = upload_sample(client, "rechnung-ok-buerobedarf.pdf").json()
    assert body["status"] == "needs_review"
    assert [issue["code"] for issue in body["issues"]] == ["processing_failed"]
