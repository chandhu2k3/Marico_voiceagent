# Phase 1 Milestone Report

- **Date:** 2026-12-09
- **Scope:** Decision record, architecture documents and Phase 1 foundation
- **Status:** Complete, with external blockers recorded

## 1. What was implemented

### Documentation and decisions

- Decision log with approved decisions, assumptions, external dependencies and unresolved items.
- Architecture overview, call lifecycle, order lifecycle, security/audit design.
- Dataset source-profile and discrepancy log.
- ADRs for the modular monolith, provider adapters and revisioned orders.
- Updated repository README with local setup and safety defaults.

### Backend

- FastAPI application shell with typed Pydantic settings.
- Safety defaults:
  - `ALLOW_REAL_CALLS=false`
  - `SYNTHETIC_DATASET_LOCK=true`
  - `CALL_RECORDING_ENABLED=false`
  - mock telephony/voice/LLM adapters
  - simulated OMS adapter
- Structured logging with request correlation.
- Error envelope with request IDs.
- CORS configuration.
- `GET /api/v1/health/live`.
- `GET /api/v1/health/ready` with PostgreSQL and Redis checks.
- `GET /` service metadata.
- OpenAPI export to `contracts/openapi.json`.
- Tests for health, readiness, CORS, error handling, safety settings and contract drift.

### Frontend

- Next.js 16 App Router shell with Tailwind CSS.
- Typed API client generated from the committed OpenAPI contract.
- Foundation status page with live backend liveness check.
- No fabricated dashboard metrics.
- Explicit display of mock/simulated adapter selections.

### Infrastructure and CI

- Docker Compose for PostgreSQL 16 and Redis 7.
- Backend and frontend Dockerfiles.
- GitHub Actions CI for lint, type checks, tests, OpenAPI drift and frontend build.
- `.gitignore` excluding secrets, raw data, build output and local environments.

## 2. Commands run

Backend:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "backend[dev]"
cd backend
..\.venv\Scripts\python.exe scripts\export_openapi.py
..\.venv\Scripts\python.exe -m ruff check app tests scripts
..\.venv\Scripts\python.exe -m ruff format --check app tests scripts
..\.venv\Scripts\python.exe -m mypy app
..\.venv\Scripts\python.exe -m pytest -q
```

Frontend:

```powershell
cd frontend
npm install
npm run api:generate
npm run lint
npm run typecheck
npm run build
```

Infrastructure:

```powershell
docker compose config --quiet
```

## 3. Verification results

| Check | Result |
|---|---|
| Backend unit/integration tests | **15 passed** |
| Ruff lint | Passed |
| Ruff format check | Passed |
| Mypy strict app check | Passed |
| OpenAPI contract drift test | Passed |
| Frontend ESLint | Passed |
| Frontend TypeScript check | Passed |
| Next.js production build | Passed |
| Compose file validation | Passed |
| API smoke test | `/api/v1/health/live` returned `200` |
| Frontend smoke test | `/` returned `200` and rendered the MARICO shell |
| Readiness without Docker engine | Returned `503`, as expected |

## 4. What works

- API starts locally and serves health and metadata endpoints.
- Liveness returns the current safety mode.
- Readiness checks PostgreSQL and Redis and fails safely when they are unavailable.
- OpenAPI is generated and the frontend has current typed API definitions.
- Frontend builds and renders the foundation page.
- Safety configuration rejects recording without policy approval.
- Production requires a non-default secret.
- Error responses use a consistent envelope with request IDs.

## 5. What remains

- Phase 2: Alembic baseline, SQLAlchemy models, authentication, RBAC, audit, idempotency and outbox.
- Phase 3: workbook inspection and ingestion.
- Phase 4: CRM, catalog, inventory and suppression.
- Phase 5: campaigns, approvals and pre-call eligibility.
- Phase 6: telephony, voice and AI adapters.
- Phase 7: orders and simulated OMS.
- Phase 8: queues, audit console and AI evaluation.
- Phase 9: hardening and pilot readiness.

## 6. Outstanding issues and blockers

| Issue | Impact | Next action |
|---|---|---|
| `data/raw/Marico_Synthetic_Data.xlsx` is missing | Dataset inspection and ingestion cannot start | Project owner supplies the workbook |
| Docker engine is not reachable locally | Full readiness with PostgreSQL/Redis not verified on this machine | Start Docker Desktop, then `docker compose up -d db redis` |
| Live telephony provider not selected | Real calls remain disabled | Compliance and provider review |
| Live voice/LLM provider not selected | Mock adapters only | Provider review and sandbox accounts |
| OMS contract not available | Simulated adapter only | ERP/OMS owner supplies contract |
| GST inclusion/exclusion unresolved | Tax display and totals remain configurable/unconfirmed | Business/finance decision |
| Official SLA values unresolved | Prototype defaults only | Operations decision |

## 7. Approval needed for Phase 2

Phase 2 will add the database baseline and security primitives:

- Alembic and SQLAlchemy foundation.
- Organisation, user, role and permission tables.
- Tenant scoping.
- Local authentication with Argon2id and refresh-token rotation.
- Append-only audit events.
- Idempotency key storage and middleware/dependency.
- Outbox foundation.
- Seed administrator and permission matrix tests.

No live provider integration or dataset ingestion will be started in Phase 2.
