#!/usr/bin/env bash
# Rebuild the whole project: raw data -> cleaned data -> database -> results -> charts -> report.
#
#   ./run_all.sh              rebuild from the cached raw responses (no network)
#   ./run_all.sh --offline    same, explicitly
#   ./run_all.sh --refresh    re-fetch every source first (polite: ~1.2s per request)
#
# The cached responses in data/raw/ are what make the first form reproducible
# offline. If data/raw/ is empty, the script collects first.

set -euo pipefail

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
export PYTHONPATH="${PYTHONPATH:-}:src"

MODE="${1:-}"

if ! $PYTHON -c "import pandas, requests, bs4, matplotlib" 2>/dev/null; then
    echo "Missing dependencies. Install them with:"
    echo "    $PYTHON -m pip install -r requirements.txt"
    exit 1
fi

if [ "$MODE" = "--refresh" ] || [ ! -d data/raw/collected ] || [ -z "$(ls -A data/raw/collected 2>/dev/null)" ]; then
    echo "==> 1/6 collect"
    $PYTHON -m egypt_jobs.cli collect -v
else
    echo "==> 1/6 collect (skipped: using cached raw responses in data/raw/)"
fi

echo "==> 2/6 clean"
$PYTHON -m egypt_jobs.cli clean

echo "==> 3/6 load into SQLite"
$PYTHON -m egypt_jobs.cli load

echo "==> 4/6 run SQL queries"
$PYTHON -m egypt_jobs.cli analyze

echo "==> 5/6 charts"
$PYTHON -m egypt_jobs.cli charts

echo "==> 6/6 report"
$PYTHON -m egypt_jobs.cli report

echo
echo "Done."
echo "  database : db/jobs.sqlite"
echo "  results  : results/*.csv"
echo "  charts   : results/charts/*.png"
echo "  report   : REPORT.md"
echo "  dashboard: streamlit run dashboard/app.py"
