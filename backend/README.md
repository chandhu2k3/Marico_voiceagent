# Backend

FastAPI application for the MARICO Intelligent Sales OS.

## Implemented

- Typed settings with safe defaults and bounded PostgreSQL/Redis timeouts.
- Structured logging and request IDs.
- `/health/live`, `/health/ready` and `/` endpoints.
- PostgreSQL schema and Alembic migration baseline.
- SQLAlchemy 2.x async models.
- Argon2id passwords, JWT access tokens and rotating opaque refresh tokens.
- Permission-based RBAC with organisation-scoped queries.
- Append-only audit events.
- Organisation/operation-scoped idempotency.
- Transactional outbox with claim, retry and stale reclaim.
- Unit and integration tests against real PostgreSQL and Redis.

No live telephony, voice, LLM or OMS integration is implemented. No dataset ingestion is implemented.

## Setup

From the repository root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
cd ..
Copy-Item .env.example .env
docker compose up -d db redis
```

Run migrations and seed a local admin from `backend`:

```powershell
alembic upgrade head
$env:SEED_ADMIN_PASSWORD="use-a-long-local-password"
python scripts/seed_admin.py
```

Run the API:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

## Checks

```powershell
ruff check app tests scripts alembic
ruff format --check app tests scripts alembic
mypy app
pytest -q
alembic check
```

Integration tests create and use `marico_test` on the local PostgreSQL instance and Redis database 15.

Regenerate the OpenAPI contract:

```powershell
python scripts/export_openapi.py
```
