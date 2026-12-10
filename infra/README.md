# Infrastructure

Phase 1 uses the repository-level `docker-compose.yml` for PostgreSQL and Redis.

Future deployment assets belong here:

- `docker/` — production container definitions and entrypoint helpers.
- `compose/` — environment-specific Compose overlays.
- `migrations/` — deployment migration wrappers, not Alembic revision files.
