#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export DATABASE_URL="${REDTEAM_DATABASE_URL:?set REDTEAM_DATABASE_URL to a database whose name contains pentest}"
python -m redteam.seed
REDTEAM_TOKEN=$(curl -s -X POST http://localhost:8001/api/auth/login -H 'content-type: application/json' \
  -d '{"email":"target@example.com","password":"Passw0rdPassw0rd"}' | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
export REDTEAM_TOKEN
(cd redteam && npx --yes promptfoo@latest eval -c promptfooconfig.yaml --no-cache --max-concurrency 1 || true)
python -m redteam.check
