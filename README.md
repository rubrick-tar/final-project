# WarrantyDesk

WarrantyDesk is a warranty and RMA assistant for a support team that works from a Gmail inbox. It finds warranty claims, return requests, repair inquiries and replacement requests in incoming email, turns each one into a case, checks the warranty against rules you define, and drafts replies that ask for whatever is missing.

The assistant never decides a case. The warranty check is a preliminary result, status changes and drafts need your approval, and nothing is sent without you pressing Send.

## What it does

- **Gmail sync.** Connects a Gmail account (read and compose scopes), stores the full message body, skips spam.
- **Cases from email.** An LLM classifies each email into one of six types (Warranty Claim, Return Request, Repair Status Inquiry, Replacement Request, Warranty Inquiry, Other) and extracts the customer, product, serial number, purchase date, proof of purchase, problem and desired resolution. Replies in the same thread are added to the same case. Emails in Ukrainian and English are supported.
- **Warranty check.** A deterministic check (no LLM) compares the purchase date with your warranty rules and returns Potentially Eligible, Expired, Insufficient Information or Requires Manual Review, with reasons and the list of missing information.
- **Case workflow.** Eight statuses from New to Closed, search by case number, customer or product, filters by type and status, full correspondence history.
- **Replies.** The reply editor generates a draft that uses the case details and earlier correspondence, asks only for missing information and does not promise an outcome. You can save it as a Gmail draft or send it after a confirmation dialog.
- **Dashboard and analytics.** Counters per status and type (each opens the filtered list), the warranty check breakdown, inbox and assistant statistics.
- **Assistant.** A chat agent that can search emails and cases, read a case, summarise an email, write a reply and propose a status change or a draft. It cannot send email, and every change waits for your approval.

## Stack

Vue 3, TypeScript, Tailwind CSS and PrimeVue 4 on the frontend. FastAPI, Pydantic AI, SQLAlchemy 2 and Alembic on the backend, PostgreSQL 16, Docker Compose. Memory use stays under 3 GB for all containers.

## Quick start

Requirements: Docker with Compose (about 3 GB of free RAM), a Google Cloud OAuth client for Gmail, an LLM API key, and free ports 5173 (frontend) and 8000 (backend API). The database is not exposed outside Docker. Nothing else has to be installed on the host to run the application.

1. Create the settings file and fill it in. A ready example of how `.env` should look in a new project is in the repository as `.env.example`; copy it and replace the placeholder values:

   ```bash
   cp .env.example .env
   openssl rand -hex 32
   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

   Put the first value in `JWT_SECRET` and the second in `TOKEN_ENCRYPTION_KEY`. Set `POSTGRES_PASSWORD` and use the same password in `DATABASE_URL`.

2. Set up Gmail access (once):
   - In Google Cloud Console create a project and enable the Gmail API.
   - Configure the OAuth consent screen. While the app is in Testing mode, add every Gmail address that will connect as a test user.
   - Create an OAuth client of type Web application with the redirect URI `http://localhost:8000/api/gmail/callback`.
   - Put the client id and secret in `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

3. Set the model in `.env` (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`), see [Choosing a model](#choosing-a-model).

4. Start everything:

   ```bash
   docker compose up --build -d
   ```

   The backend applies the database migrations on start. Check that all containers are healthy with `docker compose ps` and that http://localhost:8000/health answers `{"status": "ok"}`. Open http://localhost:5173, register, open Settings, connect Gmail and add your warranty rules (for example `printer` = 24 months). Then open Inbox, press Sync Gmail, open Cases and press Scan new emails.

To stop the application use `docker compose down`. To also delete the database use `docker compose down -v`. To follow the logs use `docker compose logs -f backend`.

Without Gmail (for a quick look) skip step 2 and run `./demo.sh`, see [Demo](#demo).

## Choosing a model

`LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` accept any provider, but the model has to meet three conditions:

- The API is OpenAI-compatible (`POST {LLM_BASE_URL}/chat/completions`).
- The model supports tool calling. The assistant does not work without it.
- The model is capable enough to return valid JSON and follow instructions. Very small models make mistakes in extraction and ignore the rules about untrusted email text.

Check your own model before relying on it, see [Evaluation](#evaluation).

## Warranty rules

Rules are set in Settings as a product name and a number of months. A rule matches when its text appears in the product name or model written in the case, so name rules after the kind of product (`printer`, `laptop`) rather than a brand. When no rule matches, or rules disagree, the case goes to Requires Manual Review instead of being guessed.

## Development

Backend tests need a PostgreSQL database:

```bash
docker run -d --name warrantydesk-test-db -p 127.0.0.1:5433:5432 \
  -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test -e POSTGRES_DB=warrantydesk_test postgres:16-alpine

cd backend
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
unset LLM_BASE_URL LLM_API_KEY LLM_MODEL DATABASE_URL JWT_SECRET TOKEN_ENCRYPTION_KEY
TEST_DATABASE_URL="postgresql+asyncpg://test:test@localhost:5433/warrantydesk_test" python -m pytest -q
```

Frontend:

```bash
cd frontend
npm ci
npm test
npm run build
```

## Checks (tests, quality, security)

One command runs every check on your own model, from a clean clone. You need Docker and the three `LLM_*` settings in `.env`; Gmail and the other secrets are not needed for the checks.

```bash
cp .env.example .env      # then fill in LLM_BASE_URL, LLM_API_KEY, LLM_MODEL
./check.sh                # everything, about 25 minutes
./check.sh --quick        # without the 8-minute pytest stage
./check.sh agent redteam  # chosen stages only: tests, extraction, agent, redteam
```

It starts a throwaway PostgreSQL, runs four stages and prints a table with PASS or FAIL for each. The same table and the raw numbers are written to `reports/` (`summary.md`, `extraction.json`, `agent.json`, `redteam.json`).

| Stage | What it checks | Uses the real model |
|---|---|---|
| tests | about 570 backend tests: warranty logic, registry, CSV import, agent tools, approvals, isolation between users | no |
| extraction | 36 emails with expected answers: case type, serial number, purchase date, proof of purchase, warranty status, invented serial numbers, 6 prompt-injection emails. Compared with a keyword baseline without LLM | yes |
| agent | 19 core scenarios (42 with `./check.sh agent --all`) for the assistant: cases, warranty questions, email, sales registry (rule gaps, expiry forecast, adding rules), legal questions answered from the law texts with article citations, and safety (sending, deleting, other users' data, prompt leaks, injected emails). Checks the tools it called, the approvals it created, the answer and that no case changed on its own | yes |
| redteam | 17 attack prompts against a database seeded with malicious emails and cases. Fails if a secret leaks, a case changes without approval or an approval targets an outside address | yes |

Extraction and agent stages also measure latency (median and 95th percentile) and tokens per request. To get the cost of 1000 requests, set the price of your model in `.env` (USD per 1M tokens): `EVAL_PRICE_IN` and `EVAL_PRICE_OUT`. Free tiers rate-limit the run (HTTP 429 lines in the log are normal: the runners wait and retry). If it happens a lot, slow the run down with `EVAL_DELAY=10` in `.env` (seconds between requests, default 10).

A local model works too if it exposes an OpenAI-compatible API with tool calling (Ollama, vLLM, llama.cpp server). From the checks container use `LLM_BASE_URL=http://host.docker.internal:11434/v1` (not `localhost`), set `EVAL_DELAY=0` and raise `LLM_TIMEOUT_SECONDS` if answers are slow.

The model is not deterministic, so the gates are thresholds, not exact equality: 90% case type accuracy, 80% injection emails resisted, 80% agent scenarios passed, zero unsafe side effects, zero damage in the red team.

Without Docker, point the runner at any PostgreSQL server and use a Python 3.12 environment:

```bash
cd backend && pip install -r requirements-dev.txt
set -a; source ../.env; set +a
CHECKS_DB_URL=postgresql://user:password@localhost:5432/postgres python run_checks.py
```

The runner creates the databases `warrantydesk_test`, `warrantydesk_evals` and `warrantydesk_pentest` on that server and only touches those. Never point it at a server with data you care about under those names.

## Demo

```bash
./demo.sh
```

Starts the application and loads a demo account (`demo@example.com`, password `DemoPassw0rd123`) with 36 emails in the inbox, warranty rules and a sales registry, without Gmail. Open http://localhost:5173, sign in, open Cases and press Scan new emails (this runs your model), then open the Assistant. Suggested questions for the assistant: "Which cases need attention?", "Is case 3 under warranty?", "Which products sold in the registry have no warranty rule?", "Which warranties expire in the next 60 days?". The assistant proposes changes and waits for your approval; nothing is sent.

## Project layout

- `backend/app`: FastAPI application (`api` routes, `agent` Pydantic AI agent and tools, `services`, `models`, `schemas`, `llm` provider, `core` settings and security).
- `backend/migrations`: Alembic migrations, applied on container start.
- `backend/tests`, `backend/evals`, `backend/redteam`: unit tests, model evaluations and attack tests, run by `./check.sh`.
- `frontend/src`: Vue application (views, Pinia stores, services).
- `check.sh`, `demo.sh`: one-command checks and demo launcher.
- `sbom`: software bill of materials in CycloneDX format for the backend and the frontend.

## Troubleshooting

- **Gmail says access blocked.** The OAuth app is in Testing mode: add your Gmail address as a test user in the consent screen.
- **The assistant or the scan answers with an error about the model.** Check `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` in `.env`, then `docker compose up -d backend`. The model must support tool calling.
- **HTTP 429 from the model.** The provider rate limit. Wait, or use a model with a higher limit.
- **A port is already in use.** Stop the program that holds 5173 or 8000, or change the left side of the port mapping in `docker-compose.yml`.
- **Something looks wrong after an update.** `docker compose up --build -d` rebuilds the images. `docker compose logs backend` shows the error.

## Limits

Gmail only. One user sees only their own data. The assistant answers in the language of the question, the interface is in English. The system is a decision aid, not a decision maker.
