"""Review workflow through the web page."""

from tests.test_processing import upload_sample


def upload(client, name="rechnung-ok-buerobedarf.pdf"):
    return upload_sample(client, name).json()


def form_for(doc, **overrides):
    data = {name: "" if value is None else str(value) for name, value in doc["fields"].items()}
    data.update(version=str(doc["version"]), reviewer="Anna")
    data.update(overrides)
    return data


def post(client, doc, action, data):
    return client.post(f"/documents/{doc['id']}/{action}", data=data, follow_redirects=False)


def test_save_corrections_redirects_and_sets_reviewer_cookie(client):
    doc = upload(client, "rechnung-ohne-nummer.pdf")
    response = post(
        client, doc, "fields", form_for(doc, invoice_number="KR-1", reviewer="Anna Müller")
    )
    assert response.status_code == 303
    assert response.headers["location"].endswith("?notice=saved")
    page = client.get(response.headers["location"]).text
    assert "Corrections saved and re-validated." in page
    assert 'value="KR-1"' in page
    assert 'value="Anna Müller"' in page  # remembered via cookie
    assert "Ready for review" in page


def test_unchanged_save(client):
    doc = upload(client)
    response = post(client, doc, "fields", form_for(doc))
    assert response.headers["location"].endswith("?notice=unchanged")


def test_invalid_input_keeps_user_values(client):
    doc = upload(client)
    response = post(client, doc, "fields", form_for(doc, gross_amount="abc", invoice_date="xx"))
    assert response.status_code == 422
    assert "Enter a number" in response.text and "Enter a valid date" in response.text
    assert 'value="abc"' in response.text


def test_missing_reviewer_name(client):
    doc = upload(client)
    response = post(client, doc, "fields", form_for(doc, invoice_number="X", reviewer=" "))
    assert response.status_code == 422
    assert "Enter your name." in response.text


def test_approve_and_final_page_is_read_only(client):
    doc = upload(client)
    response = post(client, doc, "approve", form_for(doc, comment="ok"))
    assert response.status_code == 303
    page = client.get(response.headers["location"]).text
    assert "Document approved." in page
    assert "Save corrections" not in page and "disabled" in page
    assert "Approved</strong>" in page and "Comment: ok" in page


def test_approve_with_unsaved_changes_is_refused(client):
    doc = upload(client)
    response = post(client, doc, "approve", form_for(doc, invoice_number="CHANGED"))
    assert response.status_code == 409
    assert "unsaved corrections" in response.text
    assert client.get(f"/api/documents/{doc['id']}").json()["status"] == "ready_for_review"


def test_reject_requires_reason_then_succeeds(client):
    doc = upload(client, "rechnung-fehler-summe.pdf")
    response = post(client, doc, "reject", form_for(doc))
    assert response.status_code == 422 and "Enter a reason" in response.text
    response = post(client, doc, "reject", form_for(doc, reason="Wrong total from supplier"))
    assert response.status_code == 303
    page = client.get(response.headers["location"]).text
    assert "Reason: Wrong total from supplier" in page


def test_concurrent_edit_shows_conflict(client):
    doc = upload(client)
    assert post(client, doc, "fields", form_for(doc, invoice_number="A")).status_code == 303
    response = post(client, doc, "fields", form_for(doc, invoice_number="B"))  # stale version
    assert response.status_code == 409
    assert "changed by someone else" in response.text


def test_history_shows_changes(client):
    doc = upload(client)
    post(client, doc, "fields", form_for(doc, invoice_number="RE-NEW"))
    page = client.get(f"/documents/{doc['id']}").text
    assert "<s>RE-2026-0412</s> → RE-NEW" in page
    assert "Corrected</strong>" in page and "by Anna" in page


def test_dashboard_counts_and_filter(client):
    upload(client)
    upload(client, "rechnung-fehler-summe.pdf")
    page = client.get("/").text
    assert "Elbtal Bürobedarf GmbH" in page and "1.190,00 EUR" in page  # German format
    filtered = client.get("/?status=needs_review").text
    assert "Saxonia IT-Service UG" in filtered and "Elbtal" not in filtered
    assert client.get("/?status=bogus").status_code == 200


def test_notice_query_cannot_inject_text(client):
    doc = upload(client)
    page = client.get(f"/documents/{doc['id']}?notice=<b>hacked</b>").text
    assert "hacked" not in page
