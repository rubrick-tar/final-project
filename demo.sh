#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Fill in the secrets, the LLM settings and Postgres password, then run ./demo.sh again."
  exit 1
fi

docker compose up --build -d
until docker compose exec -T backend python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health')" >/dev/null 2>&1; do sleep 2; done
docker compose exec -T backend python -m evals.demo
