#!/usr/bin/env bash
set -euo pipefail

# Usage: scripts/refresh_from_scrape.sh /path/to/export.csv "Term Name" [--truncate]
# - Merges a scraped CSV into data/raw/latest/google_trends.json
# - Optionally truncates the Postgres trends table
# - Runs the Spark batch job to persist into Postgres

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="$ROOT_DIR/.venv/bin/python"

if [[ $# -lt 2 ]]; then
  echo "Usage: $0 /path/to/export.csv \"Term Name\" [--truncate]" >&2
  exit 1
fi

CSV_PATH="$1"
TERM_NAME="$2"
TRUNCATE_FLAG="false"
if [[ ${3-} == "--truncate" ]]; then
  TRUNCATE_FLAG="true"
fi

if [[ ! -x "$PYTHON" ]]; then
  echo "Python not found at $PYTHON. Activate the venv first." >&2
  exit 1
fi

if [[ -z "${POSTGRES_URL:-}" ]]; then
  echo "POSTGRES_URL is not set. Export it before running." >&2
  exit 1
fi

if [[ ! -f "$CSV_PATH" ]]; then
  echo "CSV not found: $CSV_PATH" >&2
  exit 1
fi

echo "[1/3] Merging CSV into raw snapshot for term: $TERM_NAME"
"$PYTHON" "$ROOT_DIR/ingestion/merge_scraped_trends.py" --csv "$CSV_PATH" --term "$TERM_NAME"

if [[ "$TRUNCATE_FLAG" == "true" ]]; then
  if ! command -v psql >/dev/null 2>&1; then
    echo "psql not on PATH. Add your Postgres bin dir (e.g., /opt/homebrew/opt/postgresql@16/bin)." >&2
    exit 1
  fi
  echo "[2/3] Truncating trends table"
  psql -U postgres -d trends -c "TRUNCATE trends;"
else
  echo "[2/3] Skipping truncate (pass --truncate to clear the table first)"
fi

echo "[3/3] Running Spark batch job"
SPARK_LOCAL_IP=127.0.0.1 SPARK_LOCAL_HOSTNAME=localhost "$PYTHON" "$ROOT_DIR/process/trend_batch_job.py"

echo "Done. Restart uvicorn if it was running to pick up new data."
