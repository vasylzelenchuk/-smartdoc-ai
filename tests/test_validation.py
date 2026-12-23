from datetime import date
from decimal import Decimal

import pytest

from app.invoice import InvoiceFields
from app.validation import Severity, has_errors, validate_invoice

TODAY = date(2026, 12, 23)


def make(**overrides) -> InvoiceFields:
    values = dict(
        supplier_name="ACME GmbH",
        invoice_number="RE-1",
        invoice_date=date(2026, 12, 1),
        due_date=date(2026, 12, 31),
        net_amount=Decimal("100.00"),
        tax_rate=Decimal("19"),
        tax_amount=Decimal("19.00"),
        gross_amount=Decimal("119.00"),
        currency="EUR",
    )
    values.update(overrides)
    return InvoiceFields(**values)


def codes(fields: InvoiceFields) -> list[str]:
    return [issue.code for issue in validate_invoice(fields, today=TODAY)]


def test_valid_invoice_has_no_issues():
    assert validate_invoice(make(), today=TODAY) == []


@pytest.mark.parametrize(
    "field", ["supplier_name", "invoice_number", "invoice_date", "gross_amount", "currency"]
)
def test_required_fields(field):
    issues = validate_invoice(make(**{field: None}), today=TODAY)
    assert [(i.code, i.field, i.severity) for i in issues] == [
        ("missing_field", field, Severity.ERROR)
    ]


def test_optional_fields_may_be_missing():
    assert codes(make(due_date=None, tax_rate=None)) == []


def test_totals_mismatch_is_error():
    issues = validate_invoice(make(gross_amount=Decimal("120.00")), today=TODAY)
    assert issues[0].code == "totals_mismatch" and has_errors(issues)


def test_rounding_tolerance():
    assert codes(make(gross_amount=Decimal("119.01"))) == []


def test_tax_rate_mismatch():
    assert codes(make(tax_rate=Decimal("7"))) == ["tax_rate_mismatch"]


def test_unusual_tax_rate_is_warning_for_eur_only():
    fields = make(
        tax_rate=Decimal("20"), tax_amount=Decimal("20.00"), gross_amount=Decimal("120.00")
    )
    issues = validate_invoice(fields, today=TODAY)
    assert [(i.code, i.severity) for i in issues] == [("unusual_tax_rate", Severity.WARNING)]
    assert not has_errors(issues)
    assert codes(fields.model_copy(update={"currency": "GBP"})) == []


def test_missing_tax_warning():
    assert codes(make(tax_amount=None, tax_rate=None)) == ["tax_missing"]


def test_due_date_before_invoice_date():
    assert codes(make(due_date=date(2026, 11, 1))) == ["due_before_invoice"]


def test_date_plausibility_warnings():
    assert codes(make(invoice_date=date(2027, 1, 5), due_date=None)) == ["future_invoice_date"]
    assert codes(make(invoice_date=date(2020, 1, 1), due_date=None)) == ["old_invoice_date"]


def test_negative_amounts_warn():
    fields = make(
        net_amount=Decimal("-100"), tax_amount=Decimal("-19"), gross_amount=Decimal("-119")
    )
    assert codes(fields) == ["negative_amount"] * 3
