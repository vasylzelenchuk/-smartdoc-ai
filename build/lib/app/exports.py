"""Export of approved invoices in batches.

Each approved document is exported exactly once: creating a batch takes all approved,
not yet exported documents and links them to the batch. A batch can be downloaded again
at any time with the same content, so a failed import on the receiving side can be retried
without re-exporting or double-booking.
"""

import csv
import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.invoice import InvoiceFields
from app.models import AuditAction, AuditEvent, Document, DocumentStatus, ExportBatch
from app.workflow import WorkflowError, clean_actor, record

EXPORT_COLUMNS = [
    ("document_id", "Dokument-ID"),
    ("supplier_name", "Lieferant"),
    ("invoice_number", "Rechnungsnummer"),
    ("invoice_date", "Rechnungsdatum"),
    ("due_date", "Fälligkeitsdatum"),
    ("net_amount", "Nettobetrag"),
    ("tax_rate", "Steuersatz %"),
    ("tax_amount", "Steuerbetrag"),
    ("gross_amount", "Bruttobetrag"),
    ("currency", "Währung"),
    ("approved_at", "Freigegeben am (UTC)"),
    ("approved_by", "Freigegeben von"),
    ("original_filename", "Datei"),
]
# Characters that make spreadsheet programs treat a cell as a formula (CSV injection).
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def pending_export_query():
    return (
        select(Document)
        .where(Document.status == DocumentStatus.APPROVED, Document.export_batch_id.is_(None))
        .order_by(Document.id)
    )


def count_pending(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(pending_export_query().subquery())) or 0


def create_batch(session: Session, actor: str) -> ExportBatch:
    actor = clean_actor(actor)
    documents = list(session.scalars(pending_export_query()))
    if not documents:
        raise WorkflowError("There are no approved documents waiting for export.")
    batch = ExportBatch(created_by=actor)
    session.add(batch)
    session.flush()
    for document in documents:
        document.export_batch = batch
        record(
            session,
            document,
            actor,
            AuditAction.EXPORTED,
            document.status,
            {"export_batch_id": batch.id},
        )
    session.commit()
    return batch


def list_batches(session: Session) -> list[ExportBatch]:
    return list(session.scalars(select(ExportBatch).order_by(ExportBatch.id.desc())))


def _approval(document: Document) -> AuditEvent | None:
    approvals = [e for e in document.events if e.action == AuditAction.APPROVED]
    return approvals[-1] if approvals else None


def export_rows(batch: ExportBatch) -> list[dict[str, Any]]:
    """Typed rows (date, Decimal, datetime values) for one batch."""
    rows = []
    for document in batch.documents:
        fields = InvoiceFields.model_validate(document.fields or {})
        approval = _approval(document)
        rows.append(
            {
                "document_id": document.id,
                **fields.model_dump(),
                "approved_at": approval.at if approval else None,
                "approved_by": approval.actor if approval else None,
                "original_filename": document.original_filename,
            }
        )
    return rows


def to_json(batch: ExportBatch) -> dict[str, Any]:
    """Machine format: ISO dates, amounts as decimal strings."""

    def plain(value: Any) -> Any:
        if isinstance(value, Decimal):
            return f"{value:.2f}"
        if isinstance(value, datetime | date):
            return value.isoformat()
        return value

    return {
        "batch_id": batch.id,
        "created_at": batch.created_at.isoformat(),
        "created_by": batch.created_by,
        "invoice_count": len(batch.documents),
        "invoices": [{k: plain(v) for k, v in row.items()} for row in export_rows(batch)],
    }


def _german(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        formatted = f"{value:,.2f}"  # 1,234.56
        return formatted.replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(value, datetime):
        return value.strftime("%d.%m.%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d.%m.%Y")
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        text = "'" + text  # neutralise spreadsheet formulas from untrusted document text
    return text


def to_csv(batch: ExportBatch) -> str:
    """Spreadsheet format for German Excel: ';' separator, 1.234,56, DD.MM.YYYY, UTF-8 BOM."""
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow([header for _key, header in EXPORT_COLUMNS])
    for row in export_rows(batch):
        writer.writerow([_german(row[key]) for key, _header in EXPORT_COLUMNS])
    return buffer.getvalue()
