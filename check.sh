#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Fill in LLM_BASE_URL, LLM_API_KEY and LLM_MODEL, then run ./check.sh again."
  exit 1
fi

mkdir -p reports
status=0
docker compose --profile checks run --rm --build checks python run_checks.py "$@" || status=$?
docker compose --profile checks rm -sf test-db >/dev/null 2>&1 || true
exit $status
