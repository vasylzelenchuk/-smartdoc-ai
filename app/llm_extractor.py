"""Invoice field extraction with Claude (Anthropic API).

The stored file itself (PDF or image) is sent to Claude, so scanned documents and photos
work without a separate OCR step. Claude returns JSON constrained by a schema; the values
then go through the same validation and human review as rule-based results.

Credentials are resolved by the Anthropic SDK from the environment (`ant auth login`
profile or ANTHROPIC_API_KEY). Never put credentials in code or in the repository.
"""

import base64
import json
import logging
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

import anthropic

from app.extractors import ExtractionError, ExtractionInput, _to_fields, parse_amount, parse_date
from app.invoice import FIELD_LABELS, ExtractionResult

logger = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 16000

SYSTEM_PROMPT = """\
You read business invoices for an accounting team in a German tax advisory office.
Extract the requested fields from the attached document exactly as they are printed.

Rules:
- Copy values from the document; never calculate, correct or infer a value. If the gross
  amount printed on the invoice does not equal net plus tax, still return the printed
  numbers: a separate validation step checks the arithmetic and a person decides.
- Use null for any field that is not printed on the document.
- supplier_name: the company that issued the invoice (the seller), not the recipient.
- invoice_number: the seller's invoice number, not a customer, order or tax ID number.
- Dates as YYYY-MM-DD. Amounts as plain decimal numbers with a dot and two decimals,
  without thousands separators or currency symbols, e.g. 1190.00. tax_rate in percent,
  e.g. 19.00.
- currency: ISO 4217 code such as EUR, USD, GBP, CHF.
- For each field you return, put the shortest verbatim line or phrase from the document
  that shows the value into sources; use null where the field is null.
- If there are several tax rates, return the main rate and the total tax amount.
"""

_NULLABLE_STRING = {"type": ["string", "null"]}
OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "fields": {
            "type": "object",
            "properties": {name: _NULLABLE_STRING for name in FIELD_LABELS},
            "required": list(FIELD_LABELS),
            "additionalProperties": False,
        },
        "sources": {
            "type": "object",
            "properties": {name: _NULLABLE_STRING for name in FIELD_LABELS},
            "required": list(FIELD_LABELS),
            "additionalProperties": False,
        },
    },
    "required": ["fields", "sources"],
    "additionalProperties": False,
}

_AMOUNT_FIELDS = {"net_amount", "tax_rate", "tax_amount", "gross_amount"}
_DATE_FIELDS = {"invoice_date", "due_date"}


class ClaudeExtractor:
    reads_files = True

    def __init__(
        self,
        model: str = "claude-opus-5-6",
        effort: str = "medium",
        timeout: float = 90,
        client: anthropic.Anthropic | None = None,
    ):
        self.model = model
        self.effort = effort
        self.timeout = timeout
        self.name = f"claude:{model}"
        self._client = client

    @property
    def client(self) -> anthropic.Anthropic:
        if self._client is None:
            # Credentials come from the environment (sign-in profile or API key).
            self._client = anthropic.Anthropic(timeout=self.timeout, max_retries=2)
        return self._client

    def extract(self, source: ExtractionInput) -> ExtractionResult:
        response = self._call(source)

        if response.stop_reason != "end_turn":
            # refusal, max_tokens or schema_enforcement_failed: the output is not usable.
            raise ExtractionError(
                f"Claude did not return usable fields (stop reason: {response.stop_reason})."
            )
        text_blocks = [block.text for block in response.content if block.type == "text"]
        if not text_blocks:
            raise ExtractionError("Claude returned an empty answer.")
        try:
            data = json.loads(text_blocks[-1])
            raw_fields = data["fields"]
            raw_sources = data.get("sources") or {}
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ExtractionError("Claude returned an answer that is not valid JSON.") from exc

        fields = _to_fields({name: _convert(name, raw_fields.get(name)) for name in FIELD_LABELS})
        present = fields.model_dump()
        sources = {
            name: " ".join(str(quote).split())[:200]
            for name, quote in raw_sources.items()
            if name in FIELD_LABELS and quote and present.get(name) is not None
        }
        usage = {
            "model": response.model,
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        }
        return ExtractionResult(method=self.name, fields=fields, sources=sources, usage=usage)

    def _call(self, source: ExtractionInput):
        data = base64.standard_b64encode(source.file_path.read_bytes()).decode("ascii")
        if source.content_type == "application/pdf":
            file_block = {
                "type": "document",
                "source": {"type": "base64", "media_type": "application/pdf", "data": data},
            }
        else:
            file_block = {
                "type": "image",
                "source": {"type": "base64", "media_type": source.content_type, "data": data},
            }
        try:
            return self.client.beta.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                betas=[FALLBACK_BETA],
                # If the model declines for policy reasons, the API retries on its
                # server-defined fallback model within the same call.
                fallbacks="default",
                system=SYSTEM_PROMPT,
                output_config={
                    "effort": self.effort,
                    "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA},
                },
                messages=[
                    {
                        "role": "user",
                        "content": [
                            file_block,
                            {"type": "text", "text": "Extract the invoice fields."},
                        ],
                    }
                ],
            )
        except anthropic.AuthenticationError as exc:
            raise ExtractionError(
                "Claude API: not signed in or invalid credentials "
                "(run `ant auth login` or set ANTHROPIC_API_KEY)."
            ) from exc
        except anthropic.PermissionDeniedError as exc:
            raise ExtractionError("Claude API: these credentials may not use this model.") from exc
        except anthropic.RateLimitError as exc:
            raise ExtractionError("Claude API: rate limit reached, try again later.") from exc
        except anthropic.BadRequestError as exc:
            logger.warning("Claude API rejected the request: %s", exc.message)
            raise ExtractionError(f"Claude API rejected the request: {exc.message}") from exc
        except anthropic.APIStatusError as exc:
            raise ExtractionError(f"Claude API error (HTTP {exc.status_code}).") from exc
        except anthropic.APIConnectionError as exc:  # includes timeouts
            raise ExtractionError("Claude API not reachable (network or timeout).") from exc
        except anthropic.AnthropicError as exc:
            # e.g. no credentials found in the environment at all
            raise ExtractionError(f"Claude API is not configured: {exc}") from exc


def _convert(name: str, value: Any) -> Any:
    """Turn the model's strings into typed values; unparseable values become None."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if name in _AMOUNT_FIELDS:
        try:
            number = Decimal(text)
        except InvalidOperation:
            return parse_amount(text)  # tolerate 1.190,00 despite the instructions
        return number.quantize(Decimal("0.01")) if number.is_finite() else None
    if name in _DATE_FIELDS:
        try:
            return date.fromisoformat(text)
        except ValueError:
            return parse_date(text)
    if name == "currency":
        return text.upper()
    return text
