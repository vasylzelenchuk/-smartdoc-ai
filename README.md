# SmartDoc AI

AI-assisted invoice and document processing with deterministic validation and human review.

> **Status:** early development. Only the application skeleton (health check, start page,
> configuration, tests) exists. Upload, extraction and review are planned; see
> [`PROJECT_CONTEXT.md`](PROJECT_CONTEXT.md) for scope and roadmap.

## Stack

- Python 3.11+, FastAPI, Pydantic Settings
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

## Checks

```bash
pytest
ruff check .
ruff format --check .
```

## Data and privacy

Use synthetic sample documents only. Do not commit `.env`, API keys or real customer documents.
