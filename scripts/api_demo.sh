#!/usr/bin/env bash
# End-to-end API walkthrough: upload -> correct -> approve -> export.
# Usage: scripts/api_demo.sh [BASE_URL]   (default http://127.0.0.1:8000)
# Requires curl and python3. Uses the synthetic invoices in samples/.
# Note: samples already uploaded to the target instance are rejected as duplicates (409);
# run it against a fresh instance, e.g. SMARTDOC_DATA_DIR=/tmp/demo uvicorn app.main:app
set -euo pipefail

BASE="${1:-http://127.0.0.1:8000}"
SAMPLES="$(cd "$(dirname "$0")/.." && pwd)/samples"
# Evaluates a fixed expression from this script against the JSON response (no jq needed).
json() { python3 -c "import json,sys; d=json.load(sys.stdin); print(eval(sys.argv[1], {}, {'d': d}))" "$1"; }

echo "== Health"
curl -fsS "$BASE/health"; echo

echo "== Upload an invoice with a missing invoice number"
DOC=$(curl -fsS -F "file=@$SAMPLES/rechnung-ohne-nummer.pdf" "$BASE/api/documents")
ID=$(echo "$DOC" | json "d['id']")
echo "document $ID: status=$(echo "$DOC" | json "d['status']"), issues=$(echo "$DOC" | json "[i['code'] for i in d['issues']]")"

echo "== Correct the missing field"
VERSION=$(curl -fsS "$BASE/api/documents/$ID" | json "d['version']")
DOC=$(curl -fsS -X PATCH "$BASE/api/documents/$ID/fields" -H "Content-Type: application/json" \
  -d "{\"reviewer\": \"API Demo\", \"version\": $VERSION, \"fields\": {\"invoice_number\": \"KR-2026-17\"}}")
echo "status=$(echo "$DOC" | json "d['status']"), invoice_number=$(echo "$DOC" | json "d['fields']['invoice_number']")"

echo "== Approve"
VERSION=$(echo "$DOC" | json "d['version']")
curl -fsS -X POST "$BASE/api/documents/$ID/approve" -H "Content-Type: application/json" \
  -d "{\"reviewer\": \"API Demo\", \"version\": $VERSION, \"comment\": \"checked against order\"}" \
  | json "'status=' + d['status']"

echo "== History"
curl -fsS "$BASE/api/documents/$ID/history" | json "'\n'.join(e['action'] + ' by ' + e['actor'] for e in d)"

echo "== Export approved invoices"
BATCH=$(curl -fsS -X POST "$BASE/api/exports" -H "Content-Type: application/json" -d '{"reviewer": "API Demo"}')
echo "$BATCH" | json "'batch %s with %s invoice(s)' % (d['id'], d['invoice_count'])"
CSV_URL=$(echo "$BATCH" | json "d['csv_url']")
echo "-- CSV ($CSV_URL):"
curl -fsS "$BASE$CSV_URL"; echo
echo "== Status counts"
curl -fsS "$BASE/api/documents/stats"; echo
