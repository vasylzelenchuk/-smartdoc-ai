"""Claude extractor, tested with a fake client (no network, no cost)."""

import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app.extractors import ExtractionError, ExtractionInput
from app.llm_extractor import OUTPUT_SCHEMA, ClaudeExtractor
from tests.conftest import PNG_BYTES
from tests.test_processing import SAMPLES, upload_sample

OK_FIELDS = {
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


def answer(fields=None, sources=None, stop_reason="end_turn", text=None):
    fields = {**dict.fromkeys(OK_FIELDS), **(fields if fields is not None else OK_FIELDS)}
    sources = {**dict.fromkeys(OK_FIELDS), **(sources or {})}
    body = text if text is not None else json.dumps({"fields": fields, "sources": sources})
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=body),
        ],
        model="claude-opus-5-6",
        usage=SimpleNamespace(input_tokens=2800, output_tokens=420),
    )


class FakeClient:
    def __init__(self, response=None, error=None):
        self.calls = []
        self.response, self.error = response, error
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


def pdf_source(name="rechnung-ok-buerobedarf.pdf"):
    return ExtractionInput(text="", file_path=SAMPLES / name, content_type="application/pdf")


def test_request_shape_for_pdf():
    client = FakeClient(answer())
    ClaudeExtractor(client=client, effort="medium").extract(pdf_source())
    call = client.calls[0]
    assert call["model"] == "claude-opus-5-6"
    assert call["fallbacks"] == "default" and call["betas"] == ["server-side-fallback-2026-07-01"]
    assert call["output_config"] == {
        "effort": "medium",
        "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
    }
    block = call["messages"][0]["content"][0]
    assert block["type"] == "document"
    assert block["source"]["media_type"] == "application/pdf"
    assert "\n" not in block["source"]["data"]
    assert "never calculate" in call["system"]


def test_request_shape_for_image(tmp_path: Path):
    image = tmp_path / "scan.png"
    image.write_bytes(PNG_BYTES)
    client = FakeClient(answer())
    source = ExtractionInput(text="", file_path=image, content_type="image/png")
    ClaudeExtractor(client=client).extract(source)
    block = client.calls[0]["messages"][0]["content"][0]
    assert block["type"] == "image" and block["source"]["media_type"] == "image/png"


def test_schema_is_strict():
    assert OUTPUT_SCHEMA["additionalProperties"] is False
    for part in ("fields", "sources"):
        schema = OUTPUT_SCHEMA["properties"][part]
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) == set(OK_FIELDS)


def test_values_are_typed_and_usage_recorded():
    sources = {"gross_amount": "Gesamtbetrag   1.190,00 EUR", "invoice_number": "Nr. RE-2026-0412"}
    result = ClaudeExtractor(client=FakeClient(answer(sources=sources))).extract(pdf_source())
    assert result.method == "claude:claude-opus-5-6"
    assert result.fields.gross_amount == Decimal("1190.00")
    assert str(result.fields.invoice_date) == "2026-12-01"
    assert result.sources["gross_amount"] == "Gesamtbetrag 1.190,00 EUR"  # whitespace collapsed
    assert "supplier_name" not in result.sources  # null source dropped
    assert result.usage == {"model": "claude-opus-5-6", "input_tokens": 2800, "output_tokens": 420}


def test_tolerates_formats_and_drops_invalid_values():
    fields = {
        **OK_FIELDS,
        "gross_amount": "1.190,00",
        "invoice_date": "01.12.2026",
        "currency": "eur",
        "tax_rate": "150",
        "net_amount": "NaN",
        "due_date": "soon",
    }
    result = ClaudeExtractor(client=FakeClient(answer(fields=fields))).extract(pdf_source())
    f = result.fields
    assert f.gross_amount == Decimal("1190.00") and str(f.invoice_date) == "2026-12-01"
    assert f.currency == "EUR"
    assert f.tax_rate is None and f.net_amount is None and f.due_date is None
    assert f.invoice_number == "RE-2026-0412"


def test_null_fields_stay_missing():
    result = ClaudeExtractor(client=FakeClient(answer(fields={"supplier_name": "X"}))).extract(
        pdf_source()
    )
    assert result.fields.supplier_name == "X" and result.fields.gross_amount is None


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_unusable_stop_reasons(stop_reason):
    with pytest.raises(ExtractionError, match=stop_reason):
        ClaudeExtractor(client=FakeClient(answer(stop_reason=stop_reason))).extract(pdf_source())


def test_invalid_json():
    with pytest.raises(ExtractionError, match="not valid JSON"):
        ClaudeExtractor(client=FakeClient(answer(text="{oops"))).extract(pdf_source())


def _response(status):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return httpx2.Response(status, request=request)


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (anthropic.AuthenticationError("x", response=_response(401), body=None), "not signed in"),
        (anthropic.RateLimitError("x", response=_response(429), body=None), "rate limit"),
        (
            anthropic.BadRequestError(
                "credit balance is too low", response=_response(400), body=None
            ),
            "credit balance",
        ),
        (anthropic.InternalServerError("x", response=_response(500), body=None), "HTTP 500"),
        (
            anthropic.APIConnectionError(request=httpx2.Request("POST", "https://x")),
            "not reachable",
        ),
    ],
)
def test_api_errors_become_readable_messages(error, message):
    with pytest.raises(ExtractionError, match=message):
        ClaudeExtractor(client=FakeClient(error=error)).extract(pdf_source())


# --- pipeline integration ------------------------------------------------------------


@pytest.fixture
def claude(monkeypatch):
    """Make the pipeline use a ClaudeExtractor with a fake client."""
    state = {}

    def install(response=None, error=None):
        client = FakeClient(response, error)
        extractor = ClaudeExtractor(client=client)
        monkeypatch.setattr("app.processing.default_extractor", lambda: extractor)
        state["client"] = client
        return client

    return install


def test_pipeline_reads_images_with_claude(client, claude):
    claude(answer())
    body = client.post("/api/documents", files={"file": ("photo.png", PNG_BYTES)}).json()
    assert body["status"] == "ready_for_review"
    assert body["extraction"]["method"] == "claude:claude-opus-5-6"
    assert body["extraction"]["usage"]["input_tokens"] == 2800
    assert body["issues"] == []


def test_pipeline_validation_still_applies_to_claude_values(client, claude):
    claude(answer(fields={**OK_FIELDS, "gross_amount": "1200.00"}))
    body = upload_sample(client, "rechnung-ok-buerobedarf.pdf").json()
    assert body["status"] == "needs_review"
    assert [i["code"] for i in body["issues"]] == ["totals_mismatch"]


def test_pipeline_falls_back_to_rules_when_claude_fails(client, claude):
    claude(error=anthropic.APIConnectionError(request=httpx2.Request("POST", "https://x")))
    body = upload_sample(client, "rechnung-ok-buerobedarf.pdf").json()
    assert body["extraction"]["method"] == "rule_based_v1"
    assert body["status"] == "ready_for_review"  # a warning does not block approval
    assert [(i["code"], i["severity"]) for i in body["issues"]] == [
        ("ai_extraction_failed", "warning")
    ]
    assert "built-in rules instead" in body["issues"][0]["message"]


def test_pipeline_image_without_claude_answer_needs_manual_entry(client, claude):
    claude(answer(stop_reason="refusal"))
    body = client.post("/api/documents", files={"file": ("photo.png", PNG_BYTES)}).json()
    assert body["status"] == "needs_review"
    assert [(i["code"], i["severity"]) for i in body["issues"]] == [
        ("ai_extraction_failed", "error")
    ]


def test_settings_select_the_extractor(monkeypatch):
    from app.config import get_settings
    from app.processing import _claude_extractor, default_extractor

    monkeypatch.setenv("SMARTDOC_EXTRACTOR", "claude")
    monkeypatch.setenv("SMARTDOC_CLAUDE_EFFORT", "low")
    get_settings.cache_clear()
    _claude_extractor.cache_clear()
    try:
        extractor = default_extractor()
        assert isinstance(extractor, ClaudeExtractor)
        assert extractor.effort == "low" and extractor.model == "claude-opus-5-6"
        assert extractor._client is None  # no client and no credentials needed until used
    finally:
        get_settings.cache_clear()
        _claude_extractor.cache_clear()
