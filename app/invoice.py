"""Typed invoice data and extraction result."""

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

FIELD_LABELS: dict[str, str] = {
    "supplier_name": "Supplier",
    "invoice_number": "Invoice number",
    "invoice_date": "Invoice date",
    "due_date": "Due date",
    "net_amount": "Net amount",
    "tax_rate": "Tax rate (%)",
    "tax_amount": "Tax amount",
    "gross_amount": "Gross amount",
    "currency": "Currency",
}


class InvoiceFields(BaseModel):
    supplier_name: str | None = Field(default=None, max_length=200)
    invoice_number: str | None = Field(default=None, max_length=64)
    invoice_date: date | None = None
    due_date: date | None = None
    net_amount: Decimal | None = Field(default=None, max_digits=14, decimal_places=2)
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    tax_amount: Decimal | None = Field(default=None, max_digits=14, decimal_places=2)
    gross_amount: Decimal | None = Field(default=None, max_digits=14, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


class ExtractionResult(BaseModel):
    """Output of an extractor. Values are suggestions until a human approves them."""

    method: str
    fields: InvoiceFields
    # Field name -> the source text line the value was read from (for reviewer traceability).
    sources: dict[str, str] = Field(default_factory=dict)
    # LLM extractors: model that answered and token usage (for cost transparency).
    usage: dict[str, Any] | None = None
