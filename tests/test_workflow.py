"""Unit tests for the review workflow rules."""

from datetime import date
from decimal import Decimal

import pytest

from app.models import AuditAction, Document, DocumentStatus
from app.workflow import (
    ALLOWED_TRANSITIONS,
    InvalidInputError,
    VersionConflictError,
    WorkflowError,
    approve,
    clean_actor,
    correct_fields,
    parse_form_fields,
    reject,
    transition,
)

S = DocumentStatus
VALID_FIELDS = {
    "supplier_name": "ACME GmbH",
    "invoice_number": "RE-1",
    "invoice_date": "2026-12-01",
    "due_date": "2026-12-31",
    "net_amount": "100.00",
    "tax_rate": "19.00",
    "tax_amount": "19.00",
    "gross_amount": "119.00",
    "currency": "EUR",
}


@pytest.fixture
def session(client):
    with client.app.state.session_factory() as session:
        yield session


def make_document(session, status=S.READY_FOR_REVIEW, fields=None) -> Document:
    document = Document(
        original_filename="a.pdf",
        stored_filename=f"{id(object())}.pdf",
        content_type="application/pdf",
        size_bytes=1,
        sha256=str(id(object())),
        status=status,
        fields=fields if fields is not None else dict(VALID_FIELDS),
        issues=[],
    )
    session.add(document)
    session.commit()
    return document


def test_final_statuses_have_no_transitions():
    assert ALLOWED_TRANSITIONS[S.APPROVED] == set()
    assert ALLOWED_TRANSITIONS[S.REJECTED] == set()
    assert S.APPROVED not in ALLOWED_TRANSITIONS[S.NEEDS_REVIEW]  # errors must be fixed first


def test_transition_rejects_invalid_move(session):
    document = make_document(session, status=S.APPROVED)
    with pytest.raises(WorkflowError, match="cannot move"):
        transition(document, S.NEEDS_REVIEW)


@pytest.mark.parametrize("raw", ["", "   ", "x" * 101, "system", "SYSTEM"])
def test_clean_actor_rejects_invalid_names(raw):
    with pytest.raises(InvalidInputError):
        clean_actor(raw)


def test_clean_actor_normalises_whitespace():
    assert clean_actor("  Anna   Müller ") == "Anna Müller"


def test_parse_form_fields_formats():
    values = parse_form_fields(
        {
            "invoice_date": "01.12.2026",
            "due_date": "2026-12-31",
            "gross_amount": "1.190,00 €",
            "net_amount": "1,000.00",
            "currency": "eur",
            "supplier_name": "  ACME   GmbH ",
            "tax_rate": "",
        }
    )
    assert values == {
        "invoice_date": date(2026, 12, 1),
        "due_date": date(2026, 12, 31),
        "gross_amount": Decimal("1190.00"),
        "net_amount": Decimal("1000.00"),
        "currency": "EUR",
        "supplier_name": "ACME GmbH",
        "tax_rate": None,
    }


def test_parse_form_fields_reports_all_errors():
    with pytest.raises(InvalidInputError) as exc:
        parse_form_fields({"invoice_date": "tomorrow", "gross_amount": "abc", "net_amount": "5"})
    assert set(exc.value.errors) == {"invoice_date", "gross_amount"}


def test_correction_revalidates_and_records_changes(session):
    document = make_document(session)
    correct_fields(session, document, {"gross_amount": Decimal("120.00")}, "Anna", 1)
    assert document.status == S.NEEDS_REVIEW
    assert [issue["code"] for issue in document.issues] == ["totals_mismatch"]
    assert document.fields["gross_amount"] == "120.00"
    event = document.events[-1]
    assert (event.action, event.actor, event.from_status, event.to_status) == (
        AuditAction.CORRECTED,
        "Anna",
        S.READY_FOR_REVIEW,
        S.NEEDS_REVIEW,
    )
    assert event.details == {
        "changes": [{"field": "gross_amount", "old": "119.00", "new": "120.00"}]
    }

    correct_fields(session, document, {"gross_amount": Decimal("119.00")}, "Anna", document.version)
    assert document.status == S.READY_FOR_REVIEW and document.issues == []


def test_correction_without_changes_records_nothing(session):
    document = make_document(session)
    version = document.version
    correct_fields(session, document, {"invoice_number": "RE-1"}, "Anna", version)
    assert document.version == version and document.events == []


def test_manual_entry_for_document_without_extraction(session):
    document = make_document(session, status=S.NEEDS_REVIEW, fields={})
    updates = {k: v for k, v in parse_form_fields(VALID_FIELDS).items()}
    correct_fields(session, document, updates, "Anna", document.version)
    assert document.status == S.READY_FOR_REVIEW


def test_correction_rejects_schema_violations(session):
    document = make_document(session)
    with pytest.raises(InvalidInputError) as exc:
        correct_fields(session, document, {"currency": "EURO"}, "Anna", document.version)
    assert "currency" in exc.value.errors


def test_stale_version_is_rejected(session):
    document = make_document(session)
    correct_fields(session, document, {"invoice_number": "RE-2"}, "Anna", document.version)
    with pytest.raises(VersionConflictError):
        correct_fields(session, document, {"invoice_number": "RE-3"}, "Ben", 1)


def test_approve(session):
    document = make_document(session)
    approve(session, document, "Anna", document.version, "  looks good ")
    assert document.status == S.APPROVED
    assert document.events[-1].details == {"comment": "looks good"}
    with pytest.raises(WorkflowError):
        correct_fields(session, document, {"invoice_number": "X"}, "Anna", document.version)
    with pytest.raises(WorkflowError):
        reject(session, document, "Anna", document.version, "too late")


def test_approve_requires_ready_status(session):
    document = make_document(session, status=S.NEEDS_REVIEW)
    with pytest.raises(WorkflowError, match="Fix all validation errors"):
        approve(session, document, "Anna", document.version)


def test_approve_rechecks_stored_values(session):
    # Status says ready, but the stored values are inconsistent: approval must still fail.
    document = make_document(session, fields={**VALID_FIELDS, "gross_amount": "999.00"})
    with pytest.raises(WorkflowError, match="Fix all validation errors"):
        approve(session, document, "Anna", document.version)


def test_reject_requires_reason(session):
    document = make_document(session, status=S.NEEDS_REVIEW)
    with pytest.raises(InvalidInputError):
        reject(session, document, "Anna", document.version, "   ")
    reject(session, document, "Anna", document.version, "Duplicate of RE-0")
    assert document.status == S.REJECTED
    assert document.events[-1].details == {"reason": "Duplicate of RE-0"}
