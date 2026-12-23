# SmartDoc AI — Project Master Context

> **Purpose:** Persistent handover document for continuing development across ChatGPT chats, models, or AI coding assistants.
>
> **Portfolio target:** Business Automation Specialist — Dresden, Germany.
>
> **Status:** Project repository initialized; product scope and implementation plan defined here. Features described as planned are **not claimed to be implemented**.

---

## 1. Project identity

- **Project name:** SmartDoc AI
- **Product direction:** AI-assisted document processing and business workflow automation.
- **Portfolio objective:** Demonstrate practical skills relevant to a Business Automation Specialist role: process analysis, automation design, internal web apps, API integration, AI-assisted/agentic coding, testing, deployment, and iterative improvement.
- **GitHub remote:** `https://github.com/vasylzelenchuk/-smartdoc-ai.git`
- **Local project directory (as reported by the owner):** `/home/v/smartdoc-ai`
- **Primary branch:** `main`
- **Tracking branch:** `origin/main`
- **Repository starting point (as reported):** one `Initial commit` containing `README.md`.
- **Current state (2026-12-23):** Phases 1–5 implemented except Docker verification (intake; extraction + validation; review workflow with audit history; export; 148 passing tests). See section 14.

## 2. Target role and portfolio strategy

The project is being built to support an application for the **Business Automation Specialist** role in Dresden. The vacancy description supplied by the owner emphasizes:

1. Independent development and implementation of automations and internal apps.
2. Intensive use of AI coding tools, especially Claude Code, for coding, testing, and deployment (agentic coding).
3. Building and extending workflows, including custom apps and APIs.
4. Analyzing existing business processes and identifying automation opportunities.
5. Working closely with business departments.
6. Iteratively improving existing solutions and apps.

### How SmartDoc AI should demonstrate these skills

| Vacancy requirement | Evidence to build into the portfolio |
|---|---|
| Automation | A complete document-to-workflow automation, not just an AI chat demo |
| Internal apps | A usable dashboard for upload, review, status tracking, and exceptions |
| AI coding / agentic coding | Documented AI-assisted development workflow, with human review and tests |
| APIs | Clear API endpoints and at least one well-documented integration |
| Process analysis | Process map, pain points, assumptions, and before/after workflow |
| Collaboration with departments | User roles, review states, and a short requirements/use-case document |
| Iterative improvement | Issues, changelog, tests, and documented improvements |

**Portfolio principle:** Show a working, understandable, testable business solution. Do not inflate claims or present planned features as completed work.

## 3. Product vision

**SmartDoc AI** is a proposed document-processing and workflow-automation application for small and medium-sized businesses. Its initial demonstration scenario should resemble an administrative or accounting workflow, which is relevant to the advertised Steuerberatungsgesellschaft context.

A user should be able to submit a sample business document, have the system extract and structure key information, review the result, and move it through a simple workflow.

### Problem being addressed

Business teams often receive information in semi-structured documents such as invoices and forms. Manually opening each file, copying values into another system, checking required fields, and routing it to the next person is repetitive and can cause delays or data-entry errors.

### Proposed solution

A controlled workflow that:

1. Accepts a sample document upload.
2. Stores the document and creates a processing record.
3. Identifies or selects the document type.
4. Extracts relevant fields using an appropriate parsing/OCR/AI method.
5. Validates required fields and basic business rules.
6. Shows extracted data to a human reviewer.
7. Allows approval, correction, rejection, or escalation.
8. Tracks status and processing history.
9. Exposes documented API endpoints so the workflow can be integrated with other systems later.

AI output must be treated as a suggestion, not as unquestionable truth. Important financial or business data requires validation and human approval.

## 4. Initial MVP scope

The first version should be deliberately small and demonstrable.

### MVP features — planned

- [ ] Upload a PDF or image document.
- [ ] Show a document list with upload date, type, and processing status.
- [ ] Extract a small, defined set of fields from a sample invoice:
  - supplier name
  - invoice number
  - invoice date
  - due date (if present)
  - net amount
  - tax amount / tax rate (if present)
  - gross amount
  - currency
- [ ] Validate required fields and flag missing or inconsistent values.
- [ ] Display the source document beside the extracted fields where practical.
- [ ] Allow a reviewer to edit extracted values.
- [ ] Provide workflow statuses such as `Uploaded`, `Processing`, `Needs Review`, `Approved`, and `Rejected`.
- [ ] Keep a basic audit/history record of status changes and corrections.
- [ ] Provide a dashboard with counts by status.
- [ ] Include a small set of synthetic sample documents for demonstration.
- [ ] Add automated tests for core validation and workflow logic.
- [ ] Document how to run the application locally.

### Explicitly out of scope for the first MVP

- Direct connection to a real tax/accounting production system.
- Automatic payment execution or financial transactions.
- Autonomous approval of invoices.
- Processing real customer or employer confidential documents.
- Complex multi-company permissions and enterprise administration.
- Claims of legal, tax, or accounting compliance without proper review.

## 5. Example business workflow

```text
Document received
       |
       v
Upload and create record
       |
       v
Extract text and fields
       |
       v
Validate required fields and totals
       |
       +---- Validation issues? ---- Yes ---> Needs Review
       |                                      |
       No                                     v
       |                               Human correction
       v                                      |
Ready for review <----------------------------+
       |
       v
Human approval or rejection
       |
       +---- Approved ---> Store structured result / export
       |
       +---- Rejected ---> Record reason and close
```

This workflow is a proposed product design, not a description of already implemented behavior.

## 6. Suggested technical direction

**Decided (2026-12-23):** the owner delegated the stack choice to the AI assistant. Chosen:

- **Backend:** Python 3.11+ (developed on 3.14) + FastAPI, settings via `pydantic-settings` (`SMARTDOC_*` env vars).
- **UI:** server-rendered Jinja2 templates instead of a separate React app. Reason: one codebase and one deployable unit, faster delivery of a complete vertical slice; a SPA can be added later if the UI outgrows templates.
- **Database (from Phase 2):** SQLite via SQLAlchemy; PostgreSQL later if needed.
- **Tooling:** pytest, ruff, `pyproject.toml`, local `.venv`.

The table below is the original candidate list, kept for reference.

A pragmatic portfolio stack could be:

| Layer | Candidate | Reason |
|---|---|---|
| Frontend | React + TypeScript | Common, maintainable UI stack |
| Backend/API | Python + FastAPI | Clear API development and strong document/AI ecosystem |
| Data validation | Pydantic | Typed request and extracted-data validation |
| Database | SQLite for local MVP; PostgreSQL when needed | Simple local start, with a growth path |
| Document processing | PyMuPDF or equivalent for PDFs; OCR only when needed | Avoid unnecessary OCR complexity for text-based PDFs |
| AI extraction | Provider-neutral adapter around an LLM API | Keep the provider replaceable; validate structured output |
| Testing | pytest; frontend tests if a frontend is added | Demonstrate reliable behavior |
| Deployment | Docker after local workflow is stable | Reproducible deployment |
| Version control | Git + GitHub | Traceable changes and portfolio visibility |

### Stack selection rules

- First inspect `README.md`, repository files, and existing dependencies.
- Reuse an existing stack if one is already present and reasonable.
- Do not add a database, frontend framework, OCR engine, or LLM provider just because it appears in this proposal.
- Keep secrets in environment variables; commit only a safe `.env.example`.
- Prefer a small working end-to-end feature over a large collection of disconnected technologies.

## 7. Proposed architecture

The architecture should remain simple and modular:

- **Web UI:** document upload, list, review screen, workflow dashboard.
- **API layer:** upload, document status, extracted fields, review actions, health check.
- **Document service:** file type checks, safe storage, text extraction.
- **Extraction service:** converts extracted text into a typed structured result; AI provider is replaceable.
- **Validation service:** deterministic business rules, required fields, amount checks.
- **Workflow service:** status transitions and review history.
- **Persistence layer:** document metadata, extracted fields, workflow state, audit events.
- **Integration boundary:** future exports/webhooks/accounting-system connectors.

### Design principles

1. Keep deterministic validation separate from probabilistic AI extraction.
2. Validate all AI-generated structured data on the server.
3. Keep a link between extracted values and the source document/page when possible.
4. Make failures visible and recoverable; do not silently discard documents.
5. Log operational events without logging secrets or unnecessary personal data.
6. Use clear interfaces between services so components can be tested independently.

## 8. Security, privacy, and responsible AI

The demo should use synthetic or public sample documents only.

- Do not upload real client, employer, tax, payroll, bank, or identity documents to external AI services.
- Do not commit API keys, passwords, access tokens, private keys, or real personal data.
- Enforce file type and file size limits.
- Generate safe server-side filenames; do not trust user-supplied paths.
- Avoid exposing uploaded files publicly.
- Validate API inputs and extracted values.
- Restrict CORS and debug settings appropriately for deployment.
- Document what data is sent to any external AI provider.
- Provide a manual review path for uncertain extraction.
- Do not claim GDPR, tax-law, or accounting compliance unless it has actually been assessed and implemented.

## 9. Quality and acceptance criteria

A feature is not complete merely because it works once on a developer's machine.

For the MVP, aim for these acceptance criteria:

- A supported sample document can be uploaded and appears in the document list.
- Unsupported or oversized files are rejected with a clear error.
- Extraction returns a validated structured object or a clear failure state.
- Missing/invalid values are flagged rather than silently accepted.
- A reviewer can correct extracted fields.
- Workflow status transitions are validated by the backend.
- A document's review/status history can be inspected.
- Core business logic has automated tests.
- Setup and run instructions work from a clean checkout.
- No secrets or real customer documents are present in Git history or sample data.

## 10. Repository documentation plan

Recommended documentation files:

- `PROJECT_CONTEXT.md` — this handover and project memory document.
- `README.md` — public-facing project overview, screenshots, features, setup, demo, and limitations.
- `ARCHITECTURE.md` — components, data flow, API boundaries, and design decisions.
- `ROADMAP.md` — milestones and planned delivery sequence.
- `TODO.md` — actionable current tasks.
- `CHANGELOG.md` — user-visible changes by version/date.
- `.env.example` — names of required environment variables with placeholder values only.

Do not overwrite an existing `README.md` until its current contents have been reviewed.

## 11. Roadmap

### Phase 0 — Repository and requirements
- [x] Inspect all existing files and current Git status.
- [x] Review the existing README before changing it.
- [ ] Confirm the product use case and MVP boundaries.
- [x] Select the stack based on the actual repository and development environment.
- [x] Record initial architecture and decisions (section 6).

### Phase 1 — Working application skeleton
- [x] Create the minimum project structure.
- [x] Add configuration and environment-variable handling.
- [x] Add a health-check endpoint.
- [x] Add a minimal UI or API client.
- [x] Add basic automated tests and run instructions.

### Phase 2 — Document intake
- [x] Implement safe PDF/image upload.
- [x] Validate file type and size.
- [x] Store files safely and persist metadata.
- [x] Display uploaded documents and statuses.

### Phase 3 — Extraction and validation
- [x] Extract text from supported PDFs.
- [ ] Add OCR only for scanned documents if needed. (Deferred: such documents go to Needs Review.)
- [x] Define a typed invoice data schema.
- [x] Implement extraction behind a provider-neutral interface (rule-based implementation; LLM adapter not yet).
- [x] Add deterministic validation rules and tests.
- [x] Handle low-confidence or failed extraction explicitly.

### Phase 4 — Human review and workflow
- [x] Build the review screen.
- [x] Allow corrections to extracted values.
- [x] Implement status transitions.
- [x] Record review actions and timestamps.
- [x] Add a status dashboard.

### Phase 5 — Integration and demonstration
- [x] Add a simple CSV/JSON export or webhook. (Export batches; no webhook.)
- [x] Document API endpoints with examples. (`docs/API.md`, `scripts/api_demo.sh`)
- [x] Prepare synthetic demo documents. (`samples/`, done in Phase 3)
- [ ] Add screenshots or a short demo recording.
- [ ] Add Docker/deployment only after local setup is reliable. (`Dockerfile` written, not yet built/tested: no Docker on the dev machine.)

### Phase 6 — Portfolio polish
- [ ] Write a professional README in English.
- [ ] Explain the business problem and process improvement.
- [ ] Document architecture and trade-offs.
- [ ] Include test results that were actually run.
- [ ] Explain where AI was used and where deterministic checks/human review are used.
- [ ] Prepare a concise demo narrative for an interview.

## 12. Agentic coding workflow

The vacancy explicitly values intensive AI-assisted development. Use AI coding tools as an engineering assistant, not as an unchecked source of truth.

For each task:

1. Read this file and inspect the relevant code before proposing changes.
2. State the task, assumptions, and expected outcome.
3. Ask the coding agent to inspect before editing.
4. Make a small, focused change.
5. Review the diff; do not accept unexplained broad rewrites.
6. Run formatting, linting, type checks, and tests that exist in the project.
7. Add or update tests for changed behavior.
8. Verify the feature manually when appropriate.
9. Update `TODO.md`, `CHANGELOG.md`, and this context file when meaningful.
10. Commit only reviewed, working changes.

Record real examples of agentic development in the repository (for example, a test-driven bug fix or an API integration). Never claim a tool, agent, test, or deployment was used unless it actually was.

## 13. Git workflow

The owner reported that the repository is cloned at `/home/v/smartdoc-ai`, with `main` tracking `origin/main`.

Before work:

```bash
cd /home/v/smartdoc-ai
git status
git pull
```

After a focused change:

```bash
git diff
git add <specific-files>
git commit -m "Describe the change"
git push origin main
```

Use `git add .` only after checking `git status` and ensuring no secrets, generated files, or unrelated changes are included.

If `git push` requests authentication, use a supported secure GitHub authentication method (for example GitHub CLI login, a Personal Access Token via an appropriate credential manager, or SSH). Never paste credentials into source files or chat.

## 14. Current verified state vs. unknowns

### Confirmed from the owner's messages
- The repository is cloned in `/home/v/smartdoc-ai`.
- `origin` points to `https://github.com/vasylzelenchuk/-smartdoc-ai.git`.
- The current branch is `main`, tracking `origin/main`.
- The repository initially contained one `Initial commit` and `README.md`.
- On 2026-12-23, `git status` reported a clean working tree and `git pull` reported that the branch was up to date.
- The target vacancy is Business Automation Specialist in Dresden.
- The supplied vacancy text emphasizes automation, internal apps, AI-assisted/agentic coding, APIs, process analysis, collaboration, and iterative improvement.

### Verified by inspecting the repository (2026-12-23)
- Phase 1 skeleton exists: `app/main.py` (FastAPI, `/health`, `/` start page, `/docs` outside production), `app/config.py` (settings), `app/templates/`, `tests/` (4 tests, all passing), `pyproject.toml`, `.env.example`, `.gitignore`, `CHANGELOG.md`.
- Phase 2 (document intake) exists: `app/storage.py` (content-based type detection, size/empty/extension checks, generated filenames, atomic write), `app/services.py` (intake, SHA-256 duplicate rejection), `app/models.py` (`Document`, `DocumentStatus`, UTC timestamps), `app/db.py` (SQLite/SQLAlchemy, schema via `create_all`), `app/routers/documents.py` (JSON API), `app/routers/web.py` + `index.html` (upload form, document list).
- Checks run: `pytest` (39 passed), `ruff check`, `ruff format --check` (clean); manual smoke test on a separate server instance: API upload 201, duplicate 409, fake PDF 422, form error 400, inline file view, list page.
- Phase 3 (extraction and validation) exists: `app/pdf_text.py` (pypdf), `app/invoice.py` (typed schema), `app/extractors.py` (`InvoiceExtractor` protocol, `RuleBasedExtractor`), `app/validation.py` (deterministic rules, error/warning issues), `app/processing.py` (pipeline, runs synchronously on upload; re-run allowed unless approved/rejected), detail page `document.html`, Alembic migrations in `migrations/` (applied on startup; Phase 2 DBs are stamped then upgraded), synthetic samples in `samples/` + `scripts/make_samples.py`.
- Statuses now include `ready_for_review` (no errors, still needs human approval) in addition to `needs_review`.
- Checks run (Phase 3): `pytest` (93 passed), `ruff check`, `ruff format --check` (clean); manual smoke test on a separate instance: all 4 samples via web form reach the expected status; owner's dev DB migrated to revision 0002.
- Decision: no LLM provider yet. Extraction is fully local; an LLM extractor needs the owner's choice of provider, an API key, and a decision on what data may be sent externally.
- Phase 4 (review workflow) exists: `app/workflow.py` (`ALLOWED_TRANSITIONS`, `correct_fields`, `approve`, `reject`, form parsing, reviewer-name check, version check), `AuditEvent` model + `Document.fields` (current values; `extraction` keeps original output) + `Document.version` (SQLAlchemy optimistic locking), migration 0003, API endpoints (`PATCH /fields`, `/approve`, `/reject`, `/history`, `/stats`, `?status=`), review form + history + dashboard in templates.
- Rules decided: approval only from `ready_for_review` and only if stored values re-validate without errors; web approval refused if the form has unsaved edits; rejection needs a reason; approved/rejected are final (no reopen yet); re-processing replaces corrections and is audited.
- Checks run (Phase 4): `pytest` (132 passed), `ruff check`, `ruff format --check` (clean); manual smoke test on a separate instance (missing name 422, save 303 → ready_for_review, stale version 409, approve 303, history shows old → new, dashboard counts); owner's dev DB migrated to 0003 with existing document's fields backfilled.
- Security limitations to state honestly: no authentication/roles (reviewer name is unverified), no CSRF protection; suitable for local demo only.
- Phase 5 exists: `ExportBatch` model + `Document.export_batch_id` (migration 0004), `app/exports.py` (batching, CSV German format with formula neutralisation, JSON), `app/routers/exports.py`, `/exports` page, nav links, pending-export hint on dashboard, `docs/API.md`, `scripts/api_demo.sh`, `Dockerfile`, `.dockerignore`. `app.db.alembic_config()` locates migrations via the installed `migrations` package.
- Checks run (Phase 5): `pytest` (148 passed), `ruff` clean; `scripts/api_demo.sh` ran successfully against a fresh instance; wheel built and installed into a separate venv, app started outside the repo (migrations, upload, pages OK). Docker image NOT built (Docker unavailable).
- UI redesign done ("Belegprüfung": document sheet + Kontierungsstempel-style review grid + ink stamp on decisions; `app/static/app.css`).
- LLM extractor exists (`app/llm_extractor.py`, `ClaudeExtractor`): opt-in via `SMARTDOC_EXTRACTOR=claude`; model `claude-opus-5-6`, effort `medium`, structured output (JSON schema, nullable strings, then typed/validated locally), `fallbacks="default"` with beta `server-side-fallback-2026-07-01`, SDK `anthropic` 2.25. Sends the whole file (PDF document block or image block). Prompt forbids calculating/correcting values. Pipeline (`app/processing.py`) falls back to rules with a warning if the API fails and a text layer exists. Tests use a fake client; conftest forces `SMARTDOC_EXTRACTOR=rules`.
- NOT yet verified against the live API (no credentials on the dev machine at implementation time). Owner must sign in (`ant auth login`) or set `ANTHROPIC_API_KEY`; a live run costs money and needs the owner's approval.
- Not implemented yet: webhook, authentication/roles, CSRF protection, reopen of final documents, verified Docker deployment, screenshots/demo recording, rules-vs-Claude comparison on a sample set.

### Still unknown
- The employer's exact internal processes, systems, or data requirements.
- Which AI provider will be used for extraction.

**Next AI assistant must inspect the repository before treating any planned feature or proposed technology as implemented.**

## 15. Immediate next actions

1. Decide on the LLM extractor (provider, API key, what data may leave the machine); build and test the Docker image on a machine with Docker; Phase 6 portfolio polish (screenshots, README narrative, interview demo script).
2. Implement one complete vertical slice: sample invoice upload → extraction → validation → human review → status update.
3. Add tests and document the result.
4. Keep this file accurate as the project evolves.

---

## 16. Handover prompt for a new AI assistant

You are continuing development of **SmartDoc AI**, a portfolio project targeting a Business Automation Specialist role in Dresden, Germany.

Start by reading `PROJECT_CONTEXT.md` and `README.md`. Then inspect the actual repository tree, dependencies, source code, and Git status. Do not assume the proposed stack or planned features are already implemented.

The goal is to build a credible, working business document automation application that demonstrates process analysis, internal-app development, API integration, AI-assisted/agentic coding, testing, and iterative improvement.

Work incrementally:
- preserve existing code and decisions;
- ask before destructive changes or major architecture changes;
- distinguish confirmed facts from assumptions;
- use synthetic demo data;
- keep secrets out of Git;
- validate AI output and retain human review for important business data;
- run relevant tests and report their actual results;
- update project documentation after meaningful changes.

At the beginning of each new task, report:
1. current repository state;
2. what is already implemented;
3. the next smallest useful task;
4. files expected to change.

At the end, report:
1. what changed;
2. tests/checks actually run and their results;
3. any remaining risks or limitations;
4. the next recommended task.

**Do not restart the project from scratch. Continue from the actual repository state.**
