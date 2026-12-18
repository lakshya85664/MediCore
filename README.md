# MediCore — Synthetic Hospital Operations Platform

Technical Skills Evaluation · Project 03 · Lakshya Paliwal

MediCore is a synthetic-data demonstration, not a clinical product. It combines a Next.js role-based workspace, Express API, PostgreSQL/pgvector, Redis infrastructure and a FastAPI analytics service.

## Repository and demonstration
- Repository: https://github.com/lakshya85664/MediCore
- Local: http://localhost:8084
- Temporary HTTPS demo: https://quartered-justifier-alone.ngrok-free.dev (requires authorized access; available only while the host and tunnel run).
- CI: https://github.com/lakshya85664/MediCore/actions

## Features
Seven roles: administrator, receptionist, doctor, nurse, lab technician, billing officer and patient. Includes appointments, schedules, waiting list, consent, clinical records, billing records, audit, policy retrieval with citations, feedback/history, restricted read tools, FHIR Appointment mock and human-approved sandbox notification delivery. No real payments or messages are sent.

## Architecture
Browser → Next.js reverse proxy → Express → PostgreSQL/pgvector. Redis and FastAPI run as separate services; Redis is infrastructure, not a completed background worker. The API owns authorization and clinical data. Policy retrieval uses scoped deterministic keyword embeddings and optional OpenAI-compatible source selection. See `docs/architecture.md`.

## Fresh installation (Windows CMD)
Install Docker Desktop with Compose, Git and Python. Clone the repository with authorized access. Copy `.env.example` to `.env` and edit all placeholders locally using strong unique secrets; demo password must be at least eight characters. Never commit `.env`.

```cmd
copy .env.example .env
notepad .env
docker compose up -d --wait
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U medicore -d medicore -c "INSERT INTO tenants(id,name) VALUES('11111111-1111-4111-8111-111111111111','Synthetic Hospital') ON CONFLICT DO NOTHING"
for %f in (002 003 004 005) do docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U medicore -d medicore < database\%f.sql
docker compose -f compose.yaml -f compose.core.yaml -f compose.analytics.yaml up -d --build --wait
```

Apply migrations only to a fresh database in order; stop if any fails. For an existing initialized database, skip migration commands and use `up -d --no-build --wait` with all three Compose files. Open localhost:8084, select a demo role and enter the locally configured demo password.

## Verification
```cmd
docker compose -f compose.yaml -f compose.core.yaml -f compose.analytics.yaml exec -T api npm test
docker compose -f compose.yaml -f compose.core.yaml -f compose.analytics.yaml exec -T analytics python -m pytest -q -p no:cacheprovider
docker compose -f compose.yaml -f compose.core.yaml -f compose.analytics.yaml exec -T api npx --no-install tsx src/live-check.ts
curl -I http://localhost:8084
```

Observed: 20 API unit checks, 5 analytics tests and 16 live checks passed; first GitHub Actions run passed in 1m35s at 3676df7. Cleanup commit b78250b pushed; subsequent CI status not supplied. Live checks create synthetic fixtures. Remote patient dashboard was demonstrated; remote assistant and OAuth enforcement were not independently verified.

## Documentation and operations
- `docs/openapi.json`: API contract, 30 operations / 27 paths; response schemas are not exhaustive.
- `postman/MediCore.postman_collection.json`: request collection.
- `docs/operations.md`: deployment, backup and incident response.
- `docs/verification.md`: verification scope and gaps.
- `evidence/`: local test and service evidence.
- `.github/workflows/ci.yml`: isolated fresh database CI with test artifacts.

## Limitations
Synthetic only. No production clinical validation, permanent cloud hosting, full MCP server, real notification delivery, comprehensive cross-tenant/concurrency testing, completed backup/restore drill, production monitoring or verified live hosted model evaluation. Analytics and clinical workflows are simplified; some UI operations require UUIDs or developer tools. CI does not establish exhaustive security or assessment compliance. Keep access restricted and do not use real patient data. Stop the tunnel with Ctrl+C when finished. Never delete database volumes to stop services.
