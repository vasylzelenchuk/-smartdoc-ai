"""Review workflow through the JSON API."""

from tests.test_processing import upload_sample


def upload(client, name="rechnung-ok-buerobedarf.pdf"):
    return upload_sample(client, name).json()


def test_detail_contains_current_fields_and_version(client):
    doc = upload(client)
    assert doc["fields"] == doc["extraction"]["fields"]
    assert doc["version"] >= 1


def test_correct_then_approve(client):
    doc = upload(client, "rechnung-ohne-nummer.pdf")
    assert doc["status"] == "needs_review"
    response = client.patch(
        f"/api/documents/{doc['id']}/fields",
        json={
            "reviewer": "Anna",
            "version": doc["version"],
            "fields": {"invoice_number": "KR-2026-17"},
        },
    )
    assert response.status_code == 200
    doc = response.json()
    assert doc["status"] == "ready_for_review"
    assert doc["fields"]["invoice_number"] == "KR-2026-17"
    assert doc["extraction"]["fields"]["invoice_number"] is None  # original kept

    response = client.post(
        f"/api/documents/{doc['id']}/approve", json={"reviewer": "Anna", "version": doc["version"]}
    )
    assert response.status_code == 200 and response.json()["status"] == "approved"

    history = client.get(f"/api/documents/{doc['id']}/history").json()
    assert [(e["action"], e["actor"]) for e in history] == [
        ("uploaded", "system"),
        ("processed", "system"),
        ("corrected", "Anna"),
        ("approved", "Anna"),
    ]
    assert history[2]["details"]["changes"] == [
        {"field": "invoice_number", "old": None, "new": "KR-2026-17"}
    ]


def test_approve_with_errors_conflicts(client):
    doc = upload(client, "rechnung-fehler-summe.pdf")
    response = client.post(
        f"/api/documents/{doc['id']}/approve", json={"reviewer": "Anna", "version": doc["version"]}
    )
    assert response.status_code == 409
    assert "validation errors" in response.json()["detail"]


def test_reject(client):
    doc = upload(client)
    response = client.post(
        f"/api/documents/{doc['id']}/reject",
        json={"reviewer": "Ben", "version": doc["version"], "reason": "Not our order"},
    )
    assert response.status_code == 200 and response.json()["status"] == "rejected"
    assert client.post(f"/api/documents/{doc['id']}/process").status_code == 409


def test_stale_version_conflicts(client):
    doc = upload(client)
    body = {"reviewer": "Anna", "version": doc["version"], "fields": {"invoice_number": "A"}}
    assert client.patch(f"/api/documents/{doc['id']}/fields", json=body).status_code == 200
    body["fields"] = {"invoice_number": "B"}
    response = client.patch(f"/api/documents/{doc['id']}/fields", json=body)
    assert response.status_code == 409
    assert "changed by someone else" in response.json()["detail"]


def test_invalid_input(client):
    doc = upload(client)
    url = f"/api/documents/{doc['id']}/fields"
    unknown = {"reviewer": "A", "version": doc["version"], "fields": {"iban": "DE00"}}
    assert client.patch(url, json=unknown).status_code == 422
    reserved = {"reviewer": "system", "version": doc["version"], "fields": {"invoice_number": "X"}}
    response = client.patch(url, json=reserved)
    assert response.status_code == 422
    assert response.json()["detail"]["errors"] == {"reviewer": "'system' is reserved."}
    no_reason = {"reviewer": "A", "version": doc["version"], "reason": ""}
    assert client.post(f"/api/documents/{doc['id']}/reject", json=no_reason).status_code == 422


def test_reprocess_replaces_corrections_and_records_actor(client):
    doc = upload(client)
    doc = client.patch(
        f"/api/documents/{doc['id']}/fields",
        json={"reviewer": "Anna", "version": doc["version"], "fields": {"invoice_number": "X"}},
    ).json()
    response = client.post(
        f"/api/documents/{doc['id']}/process", json={"reviewer": "Anna", "version": doc["version"]}
    )
    assert response.json()["fields"]["invoice_number"] == "RE-2026-0412"
    last = client.get(f"/api/documents/{doc['id']}/history").json()[-1]
    assert last["action"] == "processed" and last["actor"] == "Anna"
    assert last["details"]["reprocessed_from"] == "ready_for_review"


def test_filter_and_stats(client):
    ok = upload(client)
    upload(client, "rechnung-fehler-summe.pdf")
    client.post(
        f"/api/documents/{ok['id']}/approve", json={"reviewer": "A", "version": ok["version"]}
    )
    stats = client.get("/api/documents/stats").json()
    assert stats["approved"] == 1 and stats["needs_review"] == 1 and stats["rejected"] == 0
    approved = client.get("/api/documents", params={"status": "approved"}).json()
    assert [d["id"] for d in approved] == [ok["id"]]
    assert client.get("/api/documents", params={"status": "nonsense"}).status_code == 422
