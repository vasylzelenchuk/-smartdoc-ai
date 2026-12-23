# SmartDoc AI

AI-assisted invoice and document processing with deterministic validation and human review.

> **Status:** MVP workflow works end to end: upload → text and field extraction → validation →
> human review (corrections, approve/reject) → audit history → export. Not production-ready; see
> [`PROJECT_CONTEXT.md`](PROJECT_CONTEXT.md) for scope and roadmap.

## Stack

- Python 3.11+, FastAPI, Pydantic Settings
- SQLite via SQLAlchemy 2 (file in `data/`), schema managed by Alembic (migrated on startup)
- pypdf for PDF text extraction
- Server-rendered UI with Jinja2 templates
- pytest and ruff

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env        # optional; defaults work without it
uvicorn app.main:app --reload --reload-dir app --reload-dir migrations
```

Then open <http://127.0.0.1:8000> (start page), <http://127.0.0.1:8000/health>
and <http://127.0.0.1:8000/docs> (API documentation).

## What works now

- Upload PDF, PNG or JPEG files through the web page or the API.
- The file type is detected from the file content; a mismatching extension, empty,
  oversized (default 10 MB) or unsupported file is rejected with a clear message.
- Files are stored under server-generated names in `data/uploads/`; duplicates
  (same SHA-256) are rejected.
- Document list with type, size, upload time and status.
- Each uploaded PDF is processed immediately:
  1. text is extracted from the PDF text layer;
  2. invoice fields (supplier, number, dates, net/tax/gross amounts, tax rate, currency)
     are extracted by deterministic rules for German and English invoices, each with the
     source line it was read from;
  3. business rules check required fields, net + tax = gross, tax rate vs. tax amount,
     dates and plausibility;
  4. the document goes to **Ready for review** (no errors) or **Needs review** (errors,
     no text layer, image without OCR). Nothing is approved automatically.
- Document page: file preview next to the extracted fields, issues and extracted text.
- **Human review:** the reviewer corrects values in place (German or English number formats,
  re-validated on save), then approves or rejects with a reason. Approval is only possible
  without validation errors and without unsaved edits. Approved and rejected documents are final.
- **Status transitions** are enforced on the server (`app/workflow.py`) for web and API alike.
- **Audit history:** upload, processing, every correction (old → new value), approval and
  rejection, with time and reviewer name. The original extractor output is kept unchanged.
- **Concurrent edits:** each document has a version; a change based on an outdated version is
  refused with a clear message instead of silently overwriting someone else's work.
- **Dashboard:** counts per status, list filtered by status, supplier and gross amount.
- **Export:** approved invoices are handed over in batches as CSV (German Excel format) or JSON.
  Each document is exported exactly once; batches can be downloaded again. Spreadsheet formulas
  in document text are neutralised in the CSV.

```text
uploaded → processing → needs_review ⇄ ready_for_review → approved
                              └──────────────┴──────────→ rejected (reason required)
approved → export batch (CSV / JSON)
```

The extractor sits behind a small interface (`app/extractors.py`), so an LLM-based
extractor can be added without changing validation or the workflow.

## Sample documents

`samples/` contains synthetic invoices (fictional companies) covering a correct German
invoice, a totals mismatch, a missing invoice number and an English invoice. Upload them on
the start page to see each outcome. Regenerate with `python scripts/make_samples.py`.

## API

Full guide with examples and error formats: [`docs/API.md`](docs/API.md). A runnable
end-to-end walkthrough: `scripts/api_demo.sh` (run it against a fresh instance).

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `POST` | `/api/documents` | Upload a file (multipart field `file`); `201`, `409` duplicate, `422` invalid |
| `GET` | `/api/documents` | List documents, newest first |
| `GET` | `/api/documents/{id}` | Document with extracted fields and issues |
| `GET` | `/api/documents?status=…` | Filter the list by status |
| `GET` | `/api/documents/stats` | Number of documents per status |
| `GET` | `/api/documents/{id}/history` | Audit trail |
| `PATCH` | `/api/documents/{id}/fields` | Correct values (`reviewer`, `version`, `fields`) |
| `POST` | `/api/documents/{id}/approve` | Approve (`reviewer`, `version`, optional `comment`) |
| `POST` | `/api/documents/{id}/reject` | Reject (`reviewer`, `version`, `reason`) |
| `POST` | `/api/documents/{id}/process` | Re-run extraction (replaces corrections) |
| `GET` | `/api/exports` | Pending count and export batches |
| `POST` | `/api/exports` | Export all approved, not yet exported invoices (`reviewer`) |
| `GET` | `/api/exports/{id}/invoices.csv` / `.json` | Download a batch |
| `GET` | `/api/documents/{id}/file` | View the stored file |

Example:

```bash
curl -F "file=@invoice.pdf" http://127.0.0.1:8000/api/documents
```

## Docker

A `Dockerfile` is included (Python 3.12 slim, non-root user, data in the `/data` volume,
production mode, health check). **It has not been built or tested yet** — Docker was not
available on the development machine.

```bash
docker build -t smartdoc-ai .
docker run -p 127.0.0.1:8000:8000 -v smartdoc-data:/data smartdoc-ai
```

There is no login: publish the port on `127.0.0.1` only, as above, or put the app behind an
authenticating reverse proxy.

## Database migrations

Migrations run automatically on startup. After changing `app/models.py`, add a migration:

```bash
alembic revision --autogenerate -m "describe change"
```

## Checks

```bash
pytest
ruff check .
ruff format --check .
```

## Data and privacy

Use synthetic sample documents only. Do not commit `.env`, API keys or real customer documents.
Processing currently runs fully locally; no document data is sent to external services.

## Known limitations

- No OCR: scanned PDFs and images go to *Needs review* for manual entry.
- Rule-based extraction covers common German/English label layouts, not every invoice format.
- Processing runs synchronously during upload.
- No login: the reviewer name is recorded in the history but not verified. No roles or
  permissions, no CSRF protection; run it locally or behind an authenticating proxy only.
- Approved/rejected documents cannot be reopened.
