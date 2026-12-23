# Changelog

## [Unreleased]

### Added
- Extraction and validation (Phase 3): PDF text extraction (pypdf), typed invoice schema,
  rule-based extractor for German/English invoices behind a replaceable extractor interface,
  with the source line for each value.
- Deterministic validation: required fields, net + tax = gross, tax rate vs. tax amount,
  standard German VAT rates, due date order, date plausibility, negative amounts.
- Statuses `ready_for_review` / `needs_review`; scanned PDFs, images and processing failures
  are recorded as issues instead of being lost.
- Document detail page (preview, fields, issues, extracted text) and re-run endpoint.
- Alembic migrations, applied on startup (existing Phase 2 databases are adopted).
- Synthetic sample invoices in `samples/` and their generator script.
- 93 automated tests.
- Document intake (Phase 2): upload PDF/PNG/JPEG via web form and `POST /api/documents`.
- File type detection from content (magic bytes), extension check, size limit, empty-file
  check, duplicate detection by SHA-256; rejected uploads leave no files behind.
- Safe storage under generated filenames in `data/uploads/`; display filenames sanitized.
- SQLite persistence (SQLAlchemy) with `documents` table and workflow status field.
- Document list page and API endpoints to list, get and view documents.
- 39 automated tests.
- Application skeleton: FastAPI app with `/health` endpoint and start page (Jinja2).
- Configuration via environment variables (`SMARTDOC_*`), `.env.example`.
- pytest test suite (4 tests) and ruff configuration.
- Run instructions in `README.md`.
