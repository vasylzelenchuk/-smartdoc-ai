"""Invoice field extraction.

Extractors share one interface: the deterministic rule-based extractor here and the
LLM-based one in `app.llm_extractor`. Whatever produced the values, they are validated
by `app.validation` and reviewed by a human.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from app.invoice import ExtractionResult, InvoiceFields


@dataclass(frozen=True)
class ExtractionInput:
    """What an extractor may look at: the PDF text layer and the stored file itself."""

    text: str  # empty for images and scanned PDFs
    file_path: Path
    content_type: str


class ExtractionError(RuntimeError):
    """Extraction could not produce a result; the message is safe to show to users."""


class InvoiceExtractor(Protocol):
    name: str
    # True if the extractor reads the file itself (works without a text layer).
    reads_files: bool

    def extract(self, source: ExtractionInput) -> ExtractionResult: ...


# --- value parsers ---------------------------------------------------------------

# Thousands separators: "." "," or "'" (not spaces, which would merge separate numbers).
_AMOUNT_RE = re.compile(r"-?\d{1,3}(?:[.,']\d{3})+(?:[.,]\d{1,2})?|-?\d+(?:[.,]\d{1,2})?")
_DATE_PATTERNS = [
    (re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b"), ("d", "m", "y")),
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), ("y", "m", "d")),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), ("d", "m", "y")),
]
_CURRENCIES = {
    "EUR": "EUR",
    "€": "EUR",
    "USD": "USD",
    "$": "USD",
    "CHF": "CHF",
    "GBP": "GBP",
    "£": "GBP",
}
_CURRENCY_RE = re.compile(r"\b(EUR|USD|CHF|GBP)\b|([€$£])")


def parse_amount(raw: str) -> Decimal | None:
    """Parse German (1.234,56) and English (1,234.56) formatted amounts."""
    s = raw.strip().replace(" ", "").replace("'", "")
    if not s:
        return None
    last_dot, last_comma = s.rfind("."), s.rfind(",")
    decimal_sep = None
    if last_dot >= 0 and last_comma >= 0:
        decimal_sep = "." if last_dot > last_comma else ","
    elif last_comma >= 0 or last_dot >= 0:
        sep = "," if last_comma >= 0 else "."
        # One separator followed by exactly 3 digits is a thousands separator (1.234).
        decimals = len(s) - s.rfind(sep) - 1
        if not (s.count(sep) == 1 and decimals == 3 and len(s.split(sep)[0].lstrip("-")) <= 3):
            decimal_sep = sep if s.count(sep) == 1 else None
    if decimal_sep:
        thousands = "," if decimal_sep == "." else "."
        s = s.replace(thousands, "").replace(decimal_sep, ".")
    else:
        s = s.replace(",", "").replace(".", "")
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def parse_date(raw: str) -> date | None:
    for pattern, order in _DATE_PATTERNS:
        if match := pattern.search(raw):
            parts = dict(zip(order, (int(g) for g in match.groups()), strict=True))
            try:
                return date(parts["y"], parts["m"], parts["d"])
            except ValueError:
                return None
    return None


def last_amount(text: str) -> Decimal | None:
    """The last amount on a line (labels such as 'MwSt 19 %' come before the amount)."""
    candidates = [m.group() for m in _AMOUNT_RE.finditer(text)]
    return parse_amount(candidates[-1]) if candidates else None


# --- rule-based extractor --------------------------------------------------------

_I = re.IGNORECASE
LABELS: dict[str, re.Pattern[str]] = {
    "invoice_number": re.compile(
        r"(rechnungs?-?\s*(?:nummer|nr\.?)|rechnung\s+nr\.?|invoice\s*(?:no\.?|number|#))"
        r"\s*[:#]?\s*",
        _I,
    ),
    "invoice_date": re.compile(r"(rechnungsdatum|invoice\s+date|^datum|^date)\s*:?\s*", _I),
    "due_date": re.compile(
        r"(f(?:ä|ae|a)llig(?:keit|keitsdatum)?(?:\s+am)?|zahlbar\s+bis|due\s+date|payment\s+due)"
        r"\s*:?\s*",
        _I,
    ),
    "net_amount": re.compile(
        r"\b(nettobetrag|summe\s+netto|gesamt\s*netto|netto|zwischensumme|subtotal|net\s+amount|net\s+total)",
        _I,
    ),
    # Excludes tax/VAT identification numbers such as "USt-IdNr." or "VAT ID".
    "tax_amount": re.compile(
        r"\b(mwst\.?|ust\.?|umsatzsteuer|mehrwertsteuer|vat|sales\s+tax|tax)"
        r"(?![\w.]*\s*-?\s*(?:id|nr|no\b|number|nummer))",
        _I,
    ),
    "gross_amount": re.compile(
        r"\b(gesamtbetrag|rechnungsbetrag|bruttobetrag|summe\s+brutto|gesamt\s*brutto|brutto|"
        r"zu\s+zahlen|amount\s+due|grand\s+total|total\s+due|total)\b",
        _I,
    ),
}
_TAX_RATE_RE = re.compile(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?)\s*%")
_INVOICE_NUMBER_RE = re.compile(r"[A-Z0-9][A-Z0-9\-/._]{1,40}", _I)
_SUPPLIER_SKIP = re.compile(r"^(rechnung|invoice|seite|page)\b", _I)


class RuleBasedExtractor:
    """Deterministic, offline extraction using label patterns for German and English invoices."""

    name = "rule_based_v1"
    reads_files = False

    def extract(self, source: ExtractionInput) -> ExtractionResult:
        return self.extract_text(source.text)

    def extract_text(self, text: str) -> ExtractionResult:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        values: dict[str, object] = {}
        sources: dict[str, str] = {}

        def put(field: str, value: object, line: str) -> None:
            if value is not None and field not in values:
                values[field] = value
                sources[field] = " ".join(line.split())[:200]  # collapse layout spacing

        for index, line in enumerate(lines):
            following = lines[index + 1] if index + 1 < len(lines) else ""
            for field, label in LABELS.items():
                match = label.search(line)
                if not match or field in values:
                    continue
                rest = line[match.end() :].strip()
                if field == "invoice_number":
                    token = _INVOICE_NUMBER_RE.search(rest or following)
                    put(field, token.group().rstrip("._/-") if token else None, line)
                elif field in ("invoice_date", "due_date"):
                    put(field, parse_date(rest) or parse_date(following), line)
                elif field == "tax_amount":
                    if rate := _TAX_RATE_RE.search(line):
                        put("tax_rate", parse_amount(rate.group(1)), line)
                        rest = line[rate.end() :]
                    put(field, last_amount(rest), line)
                else:
                    if field == "gross_amount" and LABELS["net_amount"].search(line):
                        continue  # e.g. "Gesamt netto" is the net amount
                    put(field, last_amount(rest), line)

        for line in lines:
            if currency := _CURRENCY_RE.search(line):
                put("currency", _CURRENCIES[currency.group(1) or currency.group(2)], line)
                break
        for line in lines[:5]:
            if not _SUPPLIER_SKIP.search(line) and re.search(r"[A-Za-zÄÖÜäöüß]{2}", line):
                put("supplier_name", line[:200], line)
                break

        return ExtractionResult(method=self.name, fields=_to_fields(values), sources=sources)


def _to_fields(values: dict[str, object]) -> InvoiceFields:
    """Build typed fields, dropping individual values that fail schema validation."""
    try:
        return InvoiceFields.model_validate(values)
    except ValidationError as exc:
        bad = {str(err["loc"][0]) for err in exc.errors() if err["loc"]}
        return InvoiceFields.model_validate({k: v for k, v in values.items() if k not in bad})
