# Vercel Deployment

- **Hosted app:** https://marico-voiceagent.vercel.app
- **Vercel project:** `chandus-projects-8e891822/marico-voiceagent`
- **Repo connection:** `chandhu2k3/Marico_voiceagent`, production branch `main`
- **Shape:** one Vercel project using Vercel Services: Next.js frontend (`frontend/`) + FastAPI backend (`backend/`)
- **Database:** Neon Postgres (Vercel Marketplace integration `marico-voiceagent-db`)
- **Demo data:** organisation `marico-demo`, admin `admin@marico-demo.com`, imported synthetic workbook
- **Last verified:** 2026-12-25

## Routing

`vercel.json` rewrites:

| Public path | Service |
|---|---|
| `/api/*` | FastAPI (`backend/`, entrypoint `app.main:app`) |
| everything else | Next.js (`frontend/`) |

The browser uses same-origin API and WebSocket URLs when `NEXT_PUBLIC_API_BASE_URL` is unset in a production build. Local development still defaults to `http://127.0.0.1:8000`.

## Environment variables set in Vercel

| Variable | Value / purpose |
|---|---|
| `APP_ENV` | `production` |
| `APP_BASE_URL`, `FRONTEND_BASE_URL` | `https://marico-voiceagent.vercel.app` |
| `CORS_ORIGINS` | production URL plus localhost dev origins |
| `SECRET_KEY`, `AUTH_COOKIE_SECRET` | generated secrets stored in Vercel, not in the repo |
| `SARVAM_API_KEY` | secret stored in Vercel, not in the repo |
| `VOICE_ADAPTER`, `LLM_ADAPTER` | `sarvam` |
| `VOICE_STREAMING_TTS`, `VOICE_STT_AUTO_LANGUAGE` | `true` |
| `VOICE_MAX_CALL_SECONDS` | `240` (keeps a call inside the 300 s function duration) |
| `DATABASE_URL` | injected by the Neon integration |
| `DATABASE_POOL_SIZE` | `3` |
| `DATABASE_CONNECT_TIMEOUT_SECONDS` | `30` (Neon cold starts) |
| `BACKGROUND_JOBS_IN_API` | `false` |
| `OUTBOX_CONSUMER_ENABLED`, `CALLBACK_SCHEDULER_ENABLED` | `false` |
| `REDIS_ENABLED` | `false` for the first hosted deployment (see limits) |
| `RATE_LIMIT_ENABLED` | `true` (in-process fallback when Redis is disabled) |
| `ALLOW_REAL_CALLS` | `false` |
| `SYNTHETIC_DATASET_LOCK` | `true` |

## Database setup performed once

1. `alembic upgrade head` against Neon.
2. `python scripts/seed_admin.py` with `SEED_ADMIN_PASSWORD`.
3. `python scripts/import_workbook.py` against Neon.

Both scripts and Alembic now normalize libpq-only query parameters (`sslmode`, `channel_binding`) before handing a URL to SQLAlchemy/asyncpg, because Neon appends them and asyncpg rejects them as connect keyword arguments.

## Current hosted limits (honest)

- **Serverless FastAPI:** WebSockets work on Vercel Functions, but a connection ends at the function maximum duration. On Hobby that is 300 seconds; `VOICE_MAX_CALL_SECONDS=240` closes gracefully before the ceiling. Pro/Enterprise can raise the limit.
- **Background jobs disabled:** the outbox consumer and callback scheduler do not run in the hosted environment; admin notifications/callback dispatch are not real-time there. The API still writes outbox rows.
- **Redis disabled:** readiness reports `redis: ok / disabled`; rate limiting uses each function instance's in-memory fallback, not a shared global window. Enable Upstash/Redis via Vercel Marketplace once the integration terms are accepted, set `REDIS_URL` and `REDIS_ENABLED=true`, and redeploy.
- **No live PSTN yet:** telephony adapters remain configured as `mock`; this deployment is the hosted browser-voice prototype.
- **First production deploy:** Vercel Services is in Beta; the build produced Next.js functions and a 36 MB Python FastAPI function.

## Verification on the hosted deployment

Verified against `https://marico-voiceagent.vercel.app` after the Neon import and final deployment:

- `GET /api/v1/health/live` → `200`, `environment=production`, `voice_adapter=sarvam`, `llm_adapter=sarvam`.
- `GET /api/v1/health/ready` → `200`, `status=ready`, `database=ok`, `redis=ok (detail: disabled)`.
- Login with the demo admin → `200`; Neon contains 100 retailers, 20 packs, 1,000 purchase rows, 200 inventory lines, 3 DNC suppressions and 19 scenarios.
- Hosted WebSocket browser-voice smoke over `wss://marico-voiceagent.vercel.app`:
  - greeting audio received (20+ streaming chunks);
  - “Please speak in English.” → language event `en-IN`; English reply;
  - identity confirmation → `verify_identity` tool, then the English discovery handoff;
  - `{"type":"end"}` → `ended` event with outcome `no_order`.

Backend suite after the hosted fixes: **105 tests pass**; Ruff, Ruff format and Mypy pass. Frontend typecheck, lint and production build pass.

## Previews and future updates

GitHub pushes to `main` deploy production. Preview deployments share the same Neon database in this setup; do not run destructive tests against that database. For a fully isolated preview database, create a separate Neon branch/resource and give Preview its own `DATABASE_URL`.

For Vercel-hosted saves, keep secrets empty in git and set them only through Vercel project environment variables.
