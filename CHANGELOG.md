# Changelog

## [Unreleased]

### Added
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
