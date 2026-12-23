"""Export of approved invoices."""

import csv
import io

import pytest

from app.exports import _german
from tests.test_processing import upload_sample


def approve_sample(client, name, reviewer="Anna"):
    doc = upload_sample(client, name).json()
    response = client.post(
        f"/api/documents/{doc['id']}/approve",
        json={"reviewer": reviewer, "version": doc["version"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def create_export(client, reviewer="Ben"):
    return client.post("/api/exports", json={"reviewer": reviewer})


def test_nothing_to_export(client):
    assert client.get("/api/exports").json() == {"pending": 0, "batches": []}
    response = create_export(client)
    assert response.status_code == 409
    assert "no approved documents" in response.json()["detail"]


def test_only_approved_documents_are_exported_once(client):
    approved = approve_sample(client, "rechnung-ok-buerobedarf.pdf")
    upload_sample(client, "rechnung-fehler-summe.pdf")  # needs_review: not exported
    assert client.get("/api/exports").json()["pending"] == 1

    batch = create_export(client).json()
    assert batch["invoice_count"] == 1 and batch["created_by"] == "Ben"
    assert client.get("/api/exports").json()["pending"] == 0
    assert create_export(client).status_code == 409  # nothing new: no double export

    data = client.get(batch["json_url"]).json()
    assert [inv["document_id"] for inv in data["invoices"]] == [approved["id"]]

    second = approve_sample(client, "invoice-ok-uk.pdf")
    batch2 = create_export(client).json()
    ids = [inv["document_id"] for inv in client.get(batch2["json_url"]).json()["invoices"]]
    assert ids == [second["id"]]
    listed = client.get("/api/exports").json()["batches"]
    assert [b["id"] for b in listed] == [batch2["id"], batch["id"]]


def test_json_content(client):
    approve_sample(client, "rechnung-ok-buerobedarf.pdf")
    batch = create_export(client).json()
    invoice = client.get(batch["json_url"]).json()["invoices"][0]
    assert invoice["supplier_name"] == "Elbtal Bürobedarf GmbH"
    assert invoice["invoice_date"] == "2026-12-01"
    assert invoice["gross_amount"] == "1190.00"
    assert invoice["tax_rate"] == "19.00"
    assert invoice["approved_by"] == "Anna"
    assert invoice["approved_at"].endswith("+00:00")


def test_csv_is_formatted_for_german_excel(client):
    approve_sample(client, "rechnung-ok-buerobedarf.pdf")
    batch = create_export(client).json()
    response = client.get(batch["csv_url"])
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    text = response.content.decode("utf-8")
    assert text.startswith("\ufeff")  # BOM so Excel detects UTF-8 (umlauts)
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff")), delimiter=";"))
    header, row = rows[0], rows[1]
    record = dict(zip(header, row, strict=True))
    assert record["Lieferant"] == "Elbtal Bürobedarf GmbH"
    assert record["Rechnungsdatum"] == "01.12.2026"
    assert record["Bruttobetrag"] == "1.190,00"
    assert record["Steuersatz %"] == "19,00"
    assert record["Freigegeben von"] == "Anna"


def test_export_is_recorded_in_history(client):
    doc = approve_sample(client, "rechnung-ok-buerobedarf.pdf")
    batch = create_export(client).json()
    last = client.get(f"/api/documents/{doc['id']}/history").json()[-1]
    assert last["action"] == "exported" and last["actor"] == "Ben"
    assert last["details"] == {"export_batch_id": batch["id"]}


def test_export_requires_valid_reviewer(client):
    approve_sample(client, "rechnung-ok-buerobedarf.pdf")
    assert create_export(client, reviewer="system").status_code == 422
    assert client.get("/api/exports").json()["pending"] == 1


def test_unknown_batch_404(client):
    assert client.get("/api/exports/99/invoices.csv").status_code == 404
    assert client.get("/api/exports/99/invoices.json").status_code == 404


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ('=HYPERLINK("http://x")', '\'=HYPERLINK("http://x")'),
        ("+49 351", "'+49 351"),
        ("-1", "'-1"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("ACME GmbH", "ACME GmbH"),
        (None, ""),
    ],
)
def test_csv_neutralises_formulas_in_text(value, expected):
    assert _german(value) == expected


def test_csv_negative_amounts_stay_numbers():
    from decimal import Decimal

    assert _german(Decimal("-1234.5")) == "-1.234,50"


def test_formula_in_supplier_name_is_neutralised_end_to_end(client):
    doc = upload_sample(client, "rechnung-ok-buerobedarf.pdf").json()
    doc = client.patch(
        f"/api/documents/{doc['id']}/fields",
        json={
            "reviewer": "Anna",
            "version": doc["version"],
            "fields": {"supplier_name": "=cmd|' /C calc'!A0"},
        },
    ).json()
    client.post(
        f"/api/documents/{doc['id']}/approve", json={"reviewer": "Anna", "version": doc["version"]}
    )
    batch = create_export(client).json()
    text = client.get(batch["csv_url"]).content.decode("utf-8")
    assert ";'=cmd|" in text


def test_exports_page(client):
    page = client.get("/exports").text
    assert "No exports yet." in page and "disabled" in page
    approve_sample(client, "rechnung-ok-buerobedarf.pdf")
    assert "1 approved document waiting for export" in client.get("/").text

    response = client.post("/exports", data={"reviewer": "Ben"}, follow_redirects=False)
    assert response.status_code == 303
    page = client.get(response.headers["location"]).text
    assert "Export batch created." in page
    assert "/api/exports/1/invoices.csv" in page

    response = client.post("/exports", data={"reviewer": "Ben"})
    assert response.status_code == 409 and "no approved documents" in response.text
    response = client.post("/exports", data={"reviewer": ""})
    assert response.status_code == 422
