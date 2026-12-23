# SmartDoc AI

AI-assisted invoice and document processing with deterministic validation and human review.

> **Status:** early development. Document upload, storage and the document list work.
> Extraction, validation and review are planned; see
> [`PROJECT_CONTEXT.md`](PROJECT_CONTEXT.md) for scope and roadmap.

## Stack

- Python 3.11+, FastAPI, Pydantic Settings
- SQLite via SQLAlchemy 2 (file in `data/`, created on startup)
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

## API

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness check |
| `POST` | `/api/documents` | Upload a file (multipart field `file`); `201`, `409` duplicate, `422` invalid |
| `GET` | `/api/documents` | List documents, newest first |
| `GET` | `/api/documents/{id}` | Document metadata |
| `GET` | `/api/documents/{id}/file` | View the stored file |

Example:

```bash
curl -F "file=@invoice.pdf" http://127.0.0.1:8000/api/documents
```

## Checks

```bash
pytest
ruff check .
ruff format --check .
```

## Data and privacy

Use synthetic sample documents only. Do not commit `.env`, API keys or real customer documents.
