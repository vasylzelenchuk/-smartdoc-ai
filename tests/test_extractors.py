from datetime import date
from decimal import Decimal

import pytest

from app.extractors import RuleBasedExtractor, _to_fields, parse_amount, parse_date


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,56", "1234.56"),
        ("1,234.56", "1234.56"),
        ("1234,5", "1234.50"),
        ("1.234", "1234.00"),
        ("19,00", "19.00"),
        ("12.50", "12.50"),
        ("-5,00", "-5.00"),
        ("1.234.567,89", "1234567.89"),
        ("1,234,567.89", "1234567.89"),
        ("1'234.50", "1234.50"),
        ("0,99", "0.99"),
        ("100", "100.00"),
    ],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == Decimal(expected)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("01.12.2026", date(2026, 12, 1)),
        ("2026-12-05", date(2026, 12, 5)),
        ("5/1/2027", date(2027, 1, 5)),
        ("Datum: 1.2.2026", date(2026, 2, 1)),
        ("31.02.2026", None),
        ("no date", None),
    ],
)
def test_parse_date(raw, expected):
    assert parse_date(raw) == expected


GERMAN_INVOICE = """Muster Bürobedarf GmbH
Hauptstraße 1, 01067 Dresden
Rechnung
Rechnungs-Nr.: RE-2026/0042
Rechnungsdatum: 01.12.2026
Zahlbar bis: 31.12.2026
Nettobetrag                 1.000,00 €
MwSt. 19 %                    190,00 €
Gesamtbetrag                1.190,00 €
USt-IdNr.: DE123456789
"""


def test_extracts_german_invoice():
    result = RuleBasedExtractor().extract_text(GERMAN_INVOICE)
    fields = result.fields
    assert fields.supplier_name == "Muster Bürobedarf GmbH"
    assert fields.invoice_number == "RE-2026/0042"
    assert fields.invoice_date == date(2026, 12, 1)
    assert fields.due_date == date(2026, 12, 31)
    assert fields.net_amount == Decimal("1000.00")
    assert fields.tax_rate == Decimal("19.00")
    assert fields.tax_amount == Decimal("190.00")  # not the USt-IdNr.
    assert fields.gross_amount == Decimal("1190.00")
    assert fields.currency == "EUR"
    assert result.sources["gross_amount"].startswith("Gesamtbetrag")
    assert result.method == "rule_based_v1"


def test_extracts_english_invoice():
    text = """Northwind Ltd
Invoice
Invoice #: INV-881
Invoice Date: 2026-12-05
Due Date: 2027-01-04
Subtotal 1,500.00 GBP
VAT 20% 300.00 GBP
Total 1,800.00 GBP
VAT ID: GB123456789
"""
    fields = RuleBasedExtractor().extract_text(text).fields
    assert fields.invoice_number == "INV-881"
    assert fields.net_amount == Decimal("1500.00")
    assert fields.tax_amount == Decimal("300.00")
    assert fields.gross_amount == Decimal("1800.00")
    assert fields.currency == "GBP"


def test_label_and_value_on_separate_lines():
    text = "ACME GmbH\nRechnungsnummer:\nR-77\nRechnungsdatum:\n03.03.2026\nGesamtbetrag 10,00 EUR"
    fields = RuleBasedExtractor().extract_text(text).fields
    assert fields.invoice_number == "R-77"
    assert fields.invoice_date == date(2026, 3, 3)


def test_net_total_is_not_taken_as_gross():
    text = "X GmbH\nGesamt netto 100,00 EUR\nMwSt 19% 19,00 EUR\nGesamt brutto 119,00 EUR"
    fields = RuleBasedExtractor().extract_text(text).fields
    assert fields.net_amount == Decimal("100.00")
    assert fields.gross_amount == Decimal("119.00")


def test_unrecognised_text_returns_empty_fields():
    fields = RuleBasedExtractor().extract_text("lorem ipsum\n12345").fields
    assert fields.invoice_number is None and fields.gross_amount is None


def test_tax_rate_is_not_read_from_part_of_a_number():
    text = "X GmbH\nRechnungsnummer: A-1\nMwSt 150 % 10,00 EUR\nGesamtbetrag 20,00 EUR"
    fields = RuleBasedExtractor().extract_text(text).fields
    assert fields.tax_rate is None
    assert fields.gross_amount == Decimal("20.00")


def test_values_failing_the_schema_are_dropped_not_fatal():
    fields = _to_fields({"tax_rate": Decimal("150"), "invoice_number": "A-1", "currency": "EUR"})
    assert fields.tax_rate is None
    assert fields.invoice_number == "A-1" and fields.currency == "EUR"
