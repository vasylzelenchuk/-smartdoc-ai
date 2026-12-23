"""JSON API for exporting approved invoices."""

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.db import SessionDep
from app.exports import count_pending, create_batch, list_batches, to_csv, to_json
from app.models import ExportBatch
from app.workflow import InvalidInputError, WorkflowError

router = APIRouter(prefix="/api/exports", tags=["exports"])


class ExportCreateIn(BaseModel):
    reviewer: str = Field(min_length=1, max_length=100)


class ExportBatchOut(BaseModel):
    id: int
    created_at: str
    created_by: str
    invoice_count: int
    csv_url: str
    json_url: str


class ExportOverviewOut(BaseModel):
    pending: int = Field(description="Approved documents not yet exported.")
    batches: list[ExportBatchOut]


def _out(batch: ExportBatch) -> ExportBatchOut:
    return ExportBatchOut(
        id=batch.id,
        created_at=batch.created_at.isoformat(),
        created_by=batch.created_by,
        invoice_count=len(batch.documents),
        csv_url=f"/api/exports/{batch.id}/invoices.csv",
        json_url=f"/api/exports/{batch.id}/invoices.json",
    )


def _get_or_404(session, batch_id: int) -> ExportBatch:
    batch = session.get(ExportBatch, batch_id)
    if batch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Export batch not found.")
    return batch


@router.get("", response_model=ExportOverviewOut)
def get_exports(session: SessionDep) -> ExportOverviewOut:
    """Export batches (newest first) and the number of documents waiting for export."""
    return ExportOverviewOut(
        pending=count_pending(session), batches=[_out(b) for b in list_batches(session)]
    )


@router.post("", response_model=ExportBatchOut, status_code=status.HTTP_201_CREATED)
def post_export(body: ExportCreateIn, session: SessionDep) -> ExportBatchOut:
    """Create a batch with all approved documents that have not been exported yet."""
    try:
        return _out(create_batch(session, body.reviewer))
    except InvalidInputError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, {"message": str(exc), "errors": exc.errors}
        ) from exc
    except WorkflowError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.get("/{batch_id}/invoices.json")
def get_export_json(batch_id: int, session: SessionDep) -> dict:
    """Batch content in machine format (ISO dates, decimal strings)."""
    return to_json(_get_or_404(session, batch_id))


@router.get("/{batch_id}/invoices.csv", response_class=Response)
def get_export_csv(batch_id: int, session: SessionDep) -> Response:
    """Batch content as CSV for German Excel (semicolon, 1.234,56, DD.MM.YYYY)."""
    batch = _get_or_404(session, batch_id)
    return Response(
        to_csv(batch).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="smartdoc-export-{batch.id}.csv"'},
    )
