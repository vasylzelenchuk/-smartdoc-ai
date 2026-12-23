# Changelog

## [Unreleased]

### Added
- Optional Claude extractor (`SMARTDOC_EXTRACTOR=claude`, `app/llm_extractor.py`): sends the
  PDF or image to Claude (`claude-opus-5-6`), schema-constrained JSON output with source
  quotes, server-side refusal fallback, readable API error messages, token usage stored per
  document. Reads scanned PDFs and images. Falls back to the rules with a warning when the
  API fails. Extractor interface now receives the file as well as the text layer.
- 20 tests for the Claude extractor using a fake client (no network calls in tests).

### Changed
- New visual design ("Belegprüfung"): the document is shown as a sheet on a desk next to a
  review sheet modelled on a paper Kontierungsstempel; approval and rejection leave an ink
  stamp (FREIGEGEBEN / ABGELEHNT) on the document. Status-first inbox headline, status tabs,
  amounts and dates in German format, source lines shown as quotations, history timeline,
  responsive layout, visible keyboard focus, reduced-motion support. Stylesheet moved to
  `app/static/app.css`.

### Added
- Export (Phase 5): approved invoices in batches; each document exported exactly once,
  batches downloadable again. CSV for German Excel (`;`, `1.234,56`, `DD.MM.YYYY`, UTF-8 BOM,
  formula neutralisation) and JSON for systems. Export page, API endpoints, audit event,
  migration 0004.
- `docs/API.md` and `scripts/api_demo.sh` (end-to-end API walkthrough, verified against a
  fresh instance).
- `Dockerfile` and `.dockerignore` (not yet built or tested).
- 148 automated tests.

### Fixed
- Migrations now also run from an installed package (no dependency on `alembic.ini` or the
  working directory); verified with a wheel install started outside the repository.
- Human review workflow (Phase 4): in-place corrections with re-validation, approve (only
  without errors) and reject (reason required); approved/rejected documents are final.
- Server-side status transition rules shared by web UI and API.
- Audit history (`audit_events`): upload, processing, corrections with old/new values,
  approval, rejection, with time and reviewer name; shown on the document page and via API.
- Optimistic locking (document `version`) to prevent silent overwrites by concurrent reviewers.
- Dashboard with counts per status and status filter; API `stats`, `history`, `fields`,
  `approve`, `reject` endpoints.
- Migration 0003 (current fields backfilled from extraction).
- 132 automated tests.

### Changed
- Re-running extraction now requires a reviewer name in the web UI and is recorded in the history.
- Dev server command limits reloading to `app/` and `migrations/`.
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
