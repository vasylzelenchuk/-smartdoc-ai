# SmartDoc AI

AI-assisted invoice and document processing with deterministic validation and human review.

> **Status:** early development. Upload, text extraction from PDFs, rule-based invoice field
> extraction and validation work. Human review/approval and corrections are planned; see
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
uvicorn app.main:app --reload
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

The extractor sits behind a small interface (`app/extractors.py`), so an LLM-based
extractor can be added without changing validation or the workflow.

## Sample documents

`samples/` contains synthetic invoices (fictional companies) covering a correct German
invoice, a totals mismatch, a missing invoice number and an English invoice. Upload them on
the start page to see each outcome. Regenerate with `python scripts/make_samples.py`.

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `POST` | `/api/documents` | Upload a file (multipart field `file`); `201`, `409` duplicate, `422` invalid |
| `GET` | `/api/documents` | List documents, newest first |
| `GET` | `/api/documents/{id}` | Document with extracted fields and issues |
| `POST` | `/api/documents/{id}/process` | Re-run extraction and validation |
| `GET` | `/api/documents/{id}/file` | View the stored file |

Example:

```bash
curl -F "file=@invoice.pdf" http://127.0.0.1:8000/api/documents
```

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
