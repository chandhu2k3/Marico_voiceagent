# Phase 2 Milestone Report

- **Date:** 2026-12-09
- **Scope:** Repository audit, connectivity recovery, Phase 1 verification and Phase 2 identity/platform baseline
- **Status:** Complete

## 1. Audit findings

- The repository contains the Phase 1 backend/frontend foundation.
- `backend/alembic/versions` existed but was empty; there were no models, `alembic.ini`, `env.py` or migration files.
- There was no authentication, RBAC, tenant scoping, audit persistence, idempotency or outbox implementation.
- Phase 1 claims were present and mostly verified, with the readiness failure described below.
- The dataset workbook is still missing; Phase 3 remains blocked.

## 2. Connectivity root cause and fix

### Exact failure

`GET /api/v1/health/ready` timed out:

- Database: `TimeoutError` after 60 seconds.
- Redis: `TimeoutError` after 5 seconds.

### Diagnosis

- PostgreSQL and Redis containers were running and healthy.
- Host sockets to `127.0.0.1`, `::1` and `localhost` connected.
- `asyncpg` and Redis application connections to `localhost` and `[::1]` timed out.
- The same clients connected successfully via `127.0.0.1` in tens of milliseconds.

### Root cause

On this Windows/Docker Desktop setup, `localhost` resolves to IPv6 first. The IPv6 Docker proxy path accepted TCP but stalled PostgreSQL and Redis application traffic. This was not a database credential, container or schema failure.

### Fix

- Changed local PostgreSQL, Redis, API and frontend defaults from `localhost` to `127.0.0.1`.
- Added `DATABASE_CONNECT_TIMEOUT_SECONDS=5` and `REDIS_CONNECT_TIMEOUT_SECONDS=5`.
- Added asyncpg connect timeout and Redis socket timeouts.
- Added pool timeout and bounded connection handling.
- Updated `.env`, `.env.example`, frontend client defaults, README and templates consistently.

### Result

`GET /api/v1/health/ready` returned:

```json
{
  "status": "ready",
  "checks": {
    "database": {"status": "ok", "latency_ms": 81.21, "detail": null},
    "redis": {"status": "ok", "latency_ms": 18.59, "detail": null}
  }
}
```

HTTP status: `200`.

A stale process from an earlier session initially held `127.0.0.1:8000` and served the old route set. It eventually cleared and was not killed by the current shell. Final verification ran successfully on the real project port `8000`.

## 3. Phase 1 verification

Verified:

- FastAPI startup.
- Safe defaults.
- Structured logging and request IDs.
- CORS and error envelopes.
- Liveness and readiness.
- OpenAPI export and TypeScript generation.
- Frontend lint, typecheck and production build.
- Compose configuration.
- Real PostgreSQL and Redis readiness.

## 4. Phase 2 implementation

### Database and migrations

- SQLAlchemy 2.x async base, mixins and model registry.
- Alembic configuration, environment and migration template.
- Baseline migration `b9ba1491c6eb`.
- Tables:
  - `organizations`
  - `users`
  - `roles`
  - `permissions`
  - `user_roles`
  - `role_permissions`
  - `refresh_tokens`
  - `audit_events`
  - `idempotency_keys`
  - `outbox_events`

### Authentication

- Argon2id password hashing.
- 12-character minimum password policy.
- JWT access tokens with issuer/audience, expiry and token type.
- Opaque refresh tokens hashed with SHA-256 at rest.
- Refresh rotation, revocation and replay rejection.
- Generic invalid-credentials response.
- Local admin seed script requiring `SEED_ADMIN_PASSWORD`.

### RBAC and tenant isolation

- Roles: `admin`, `sales_manager`, `sales_operator`, `distributor`.
- Permissions: `organization.read`, `users.read`, `users.create`, `audit.read`, `outbox.read`.
- Permissions enforced server-side by dependency.
- Organisation-scoped user, audit and outbox queries.
- Client-supplied organisation IDs rejected by request validation.
- Cross-tenant access tests.

### Audit

- Append-only `audit_events` records with actor, organisation, action, entity, before/after, request ID, IP and user agent.
- Logged actions include login success/failure, refresh and user creation.
- Audit query endpoint is permission-protected and organisation-scoped.

### Idempotency

- Organisation/operation/key uniqueness in PostgreSQL.
- Request fingerprint and stored response.
- Replay with `Idempotency-Replayed: true`.
- Conflict on same key with different payload.
- In-progress rejection.
- Expiry handling.
- Applied to user creation as the first business mutation.

### Transactional outbox

- `outbox_events` committed in the same transaction as user creation.
- `FOR UPDATE SKIP LOCKED` claiming.
- Attempt counting, bounded exponential backoff, terminal failure state.
- Stale processing reclaim.
- Processed events are no longer claimable.

## 5. Files changed or added

### Backend application

- `backend/app/main.py`
- `backend/app/api/deps.py`
- `backend/app/api/v1/router.py`
- `backend/app/api/v1/endpoints/auth.py`
- `backend/app/api/v1/endpoints/admin.py`
- `backend/app/api/v1/endpoints/audit.py`
- `backend/app/api/v1/endpoints/health.py`
- `backend/app/core/config.py`
- `backend/app/core/db.py`
- `backend/app/core/redis.py`
- `backend/app/db/base.py`
- `backend/app/db/mixins.py`
- `backend/app/db/registry.py`
- `backend/app/modules/identity/models.py`
- `backend/app/modules/identity/constants.py`
- `backend/app/modules/identity/schemas.py`
- `backend/app/modules/identity/security.py`
- `backend/app/modules/identity/service.py`
- `backend/app/modules/identity/bootstrap.py`
- `backend/app/modules/audit/models.py`
- `backend/app/modules/audit/schemas.py`
- `backend/app/modules/audit/service.py`
- `backend/app/modules/platform/models.py`
- `backend/app/modules/platform/idempotency.py`
- `backend/app/modules/platform/outbox.py`
- `backend/app/modules/platform/schemas.py`

### Backend configuration and migrations

- `backend/pyproject.toml`
- `backend/alembic.ini`
- `backend/alembic/env.py`
- `backend/alembic/script.py.mako`
- `backend/alembic/versions/b9ba1491c6eb_phase_2_identity_audit_idempotency_.py`
- `backend/scripts/seed_admin.py`
- `backend/README.md`

### Tests

- `backend/tests/integration/conftest.py`
- `backend/tests/integration/test_auth.py`
- `backend/tests/integration/test_admin_tenant.py`
- `backend/tests/integration/test_idempotency_outbox.py`
- `backend/tests/integration/test_infrastructure.py`
- `backend/tests/unit/test_security.py`
- Existing Phase 1 tests updated.

### Frontend, docs and CI

- `frontend/src/app/page.tsx`
- `frontend/src/lib/api/client.ts`
- `frontend/.env.example`
- `contracts/openapi.json`
- `frontend/src/lib/api/generated/schema.d.ts`
- `.github/workflows/ci.yml`
- `.env.example`
- `README.md`
- `docs/decisions/decision-log.md`
- `docs/architecture/overview.md`
- `docs/architecture/security-and-audit.md`
- `docs/adr/0004-auth-rbac-tenancy.md`
- `docs/adr/0005-idempotency-outbox.md`
- `docs/reports/phase-2.md`

## 6. Verification results

| Check | Result |
|---|---|
| Alembic upgrade on development database | Passed |
| Alembic downgrade base on isolated database | Passed |
| Alembic re-upgrade to head | Passed |
| `alembic check` | No new upgrade operations |
| Ruff lint | Passed |
| Ruff format check | Passed |
| Mypy strict app check | Passed |
| Backend tests | **36 passed** |
| Real PostgreSQL readiness | `ok` |
| Real Redis readiness | `ok` |
| Auth login / me | Passed |
| Refresh rotation and old-token rejection | Passed |
| Logout revocation | Passed |
| Expired token rejection | Passed |
| RBAC denial | Passed |
| Cross-tenant access denial | Passed |
| Audit persistence | Passed |
| Idempotent replay | Passed |
| Idempotency conflict | Passed |
| In-progress idempotency rejection | Passed |
| Rollback leaves no idempotency/outbox residue | Passed |
| Outbox claim/retry/process | Passed |
| Outbox stale reclaim | Passed |
| Frontend lint / typecheck / build | Passed |

## 7. Outstanding issues

| Issue | Impact | Next action |
|---|---|---|
| Workbook missing at `data/raw/Marico_Synthetic_Data.xlsx` | Phase 3 cannot start | Project owner supplies workbook |
| Live telephony/voice/LLM providers not selected | Real integrations remain disabled | Compliance and provider review |
| OMS contract unavailable | Simulated OMS only | ERP/OMS owner supplies contract |
| GST treatment unresolved | Tax configuration remains unconfirmed | Business/finance decision |
| SSO deferred | Local authentication only | Future identity-provider decision |
| Official callback/complaint SLAs unresolved | Prototype defaults only | Operations decision |

## 8. Next task

Phase 3 — dataset inspection and ingestion — requires:

1. The workbook at `data/raw/Marico_Synthetic_Data.xlsx`.
2. Explicit approval to start Phase 3.

No Phase 3 code, campaign workflow, calling workflow, order workflow or AI orchestration was implemented.
