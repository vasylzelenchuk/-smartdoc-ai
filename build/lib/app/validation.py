"""Deterministic business rules for extracted invoice data.

Kept separate from extraction: the same rules apply whatever produced the values
(rules, an LLM or a human correction).
"""

from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel

from app.invoice import FIELD_LABELS, InvoiceFields

REQUIRED_FIELDS = ("supplier_name", "invoice_number", "invoice_date", "gross_amount", "currency")
KNOWN_GERMAN_VAT_RATES = {Decimal("0"), Decimal("7"), Decimal("19")}
AMOUNT_TOLERANCE = Decimal("0.01")
TAX_TOLERANCE = Decimal("0.02")


class Severity(StrEnum):
    ERROR = "error"
    WARNING = "warning"


class Issue(BaseModel):
    code: str
    severity: Severity
    message: str
    field: str | None = None


def validate_invoice(fields: InvoiceFields, today: date | None = None) -> list[Issue]:
    today = today or date.today()
    issues: list[Issue] = []

    def add(code: str, severity: Severity, message: str, field: str | None = None) -> None:
        issues.append(Issue(code=code, severity=severity, message=message, field=field))

    for name in REQUIRED_FIELDS:
        if getattr(fields, name) is None:
            add("missing_field", Severity.ERROR, f"{FIELD_LABELS[name]} is missing.", name)

    for name in ("net_amount", "tax_amount", "gross_amount"):
        value = getattr(fields, name)
        if value is not None and value < 0:
            add(
                "negative_amount",
                Severity.WARNING,
                f"{FIELD_LABELS[name]} is negative (credit note?).",
                name,
            )

    net, tax, gross = fields.net_amount, fields.tax_amount, fields.gross_amount
    if net is not None and tax is not None and gross is not None:
        if abs(net + tax - gross) > AMOUNT_TOLERANCE:
            add(
                "totals_mismatch",
                Severity.ERROR,
                f"Net {net} + tax {tax} = {net + tax}, but gross amount is {gross}.",
                "gross_amount",
            )
    elif net is not None and gross is not None and tax is None and net != gross:
        add(
            "tax_missing",
            Severity.WARNING,
            "Net and gross amounts differ, but no tax amount was found.",
            "tax_amount",
        )

    if fields.tax_rate is not None:
        if net is not None and tax is not None:
            expected = (net * fields.tax_rate / 100).quantize(Decimal("0.01"))
            if abs(expected - tax) > TAX_TOLERANCE:
                add(
                    "tax_rate_mismatch",
                    Severity.ERROR,
                    f"{fields.tax_rate} % of {net} is {expected}, but tax amount is {tax}.",
                    "tax_amount",
                )
        if fields.currency == "EUR" and fields.tax_rate not in KNOWN_GERMAN_VAT_RATES:
            add(
                "unusual_tax_rate",
                Severity.WARNING,
                f"Tax rate {fields.tax_rate} % is not a standard German VAT rate (0, 7, 19 %).",
                "tax_rate",
            )

    if fields.invoice_date is not None:
        if fields.invoice_date > today:
            add(
                "future_invoice_date",
                Severity.WARNING,
                "Invoice date is in the future.",
                "invoice_date",
            )
        if fields.invoice_date < today - timedelta(days=3 * 365):
            add(
                "old_invoice_date",
                Severity.WARNING,
                "Invoice date is more than 3 years ago.",
                "invoice_date",
            )
        if fields.due_date is not None and fields.due_date < fields.invoice_date:
            add(
                "due_before_invoice",
                Severity.ERROR,
                "Due date is before the invoice date.",
                "due_date",
            )

    return issues


def has_errors(issues: list[Issue]) -> bool:
    return any(issue.severity == Severity.ERROR for issue in issues)
