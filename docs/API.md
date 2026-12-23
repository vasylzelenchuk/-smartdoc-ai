# SmartDoc AI — API guide

Interactive documentation with request/response schemas: `http://127.0.0.1:8000/docs`
(disabled when `SMARTDOC_ENVIRONMENT=production`).

A runnable end-to-end example of everything below is in
[`scripts/api_demo.sh`](../scripts/api_demo.sh):

```bash
SMARTDOC_DATA_DIR=/tmp/smartdoc-demo uvicorn app.main:app --port 8001 &
scripts/api_demo.sh http://127.0.0.1:8001
```

## Concepts

- **Status:** `uploaded → processing → needs_review | ready_for_review → approved | rejected`.
  Transitions are enforced by the server. `approved` and `rejected` are final.
- **fields vs. extraction:** `fields` are the current values (including reviewer corrections);
  `extraction` is the original extractor output with the source line of each value.
- **version:** every change increments it. Write requests must send the version the client last
  saw; if someone changed the document in between, the request fails with `409`.
- **reviewer:** a free-text name recorded in the audit history. There is no authentication yet.
- **Amounts** are decimal strings (`"1190.00"`), **dates** ISO (`"2026-12-01"`), times UTC.

## Endpoints

| Method | Path | Success | Errors |
|---|---|---|---|
| `GET` | `/health` | 200 | |
| `POST` | `/api/documents` (multipart `file`) | 201 document | 409 duplicate, 422 invalid file |
| `GET` | `/api/documents[?status=…]` | 200 list | 422 unknown status |
| `GET` | `/api/documents/stats` | 200 counts per status | |
| `GET` | `/api/documents/{id}` | 200 document | 404 |
| `GET` | `/api/documents/{id}/file` | 200 original file | 404 |
| `GET` | `/api/documents/{id}/history` | 200 audit events | 404 |
| `PATCH` | `/api/documents/{id}/fields` | 200 document | 409 state/version, 422 input |
| `POST` | `/api/documents/{id}/approve` | 200 document | 409 errors/state/version, 422 |
| `POST` | `/api/documents/{id}/reject` | 200 document | 409 state/version, 422 no reason |
| `POST` | `/api/documents/{id}/process` | 200 document | 409 final status/version |
| `GET` | `/api/exports` | 200 pending count + batches | |
| `POST` | `/api/exports` | 201 batch | 409 nothing to export, 422 |
| `GET` | `/api/exports/{id}/invoices.json` | 200 | 404 |
| `GET` | `/api/exports/{id}/invoices.csv` | 200 | 404 |

## Examples

Upload:

```bash
curl -F "file=@samples/rechnung-ohne-nummer.pdf" http://127.0.0.1:8000/api/documents
```

Correct a field (only the fields sent are changed; `null` clears a field):

```bash
curl -X PATCH http://127.0.0.1:8000/api/documents/1/fields \
  -H "Content-Type: application/json" \
  -d '{"reviewer": "Anna", "version": 4, "fields": {"invoice_number": "KR-2026-17"}}'
```

Approve or reject:

```bash
curl -X POST http://127.0.0.1:8000/api/documents/1/approve \
  -H "Content-Type: application/json" -d '{"reviewer": "Anna", "version": 5}'

curl -X POST http://127.0.0.1:8000/api/documents/2/reject \
  -H "Content-Type: application/json" \
  -d '{"reviewer": "Anna", "version": 4, "reason": "Duplicate of RE-2026-0411"}'
```

Export all approved, not yet exported invoices and download the batch:

```bash
curl -X POST http://127.0.0.1:8000/api/exports \
  -H "Content-Type: application/json" -d '{"reviewer": "Anna"}'
curl -O http://127.0.0.1:8000/api/exports/1/invoices.csv
```

## Error format

`409` and `404` return `{"detail": "<message>"}`. Workflow input errors (`422`) return
`{"detail": {"message": "...", "errors": {"<field>": "<message>"}}}`; request schema errors use
FastAPI's standard `422` format.

## Export formats

- **JSON** (`invoices.json`): for systems. ISO dates, decimal strings, `approved_at` / `approved_by`.
- **CSV** (`invoices.csv`): for German Excel. `;` separator, UTF-8 with BOM, `1.234,56`,
  `DD.MM.YYYY`, German column names. Text starting with `= + - @` is prefixed with `'`
  so spreadsheet programs do not execute it as a formula.
- Each approved document is included in exactly one batch; a batch can be downloaded repeatedly.
