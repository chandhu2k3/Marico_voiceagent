# P0–P2 Completion Record — 2026-12-10

- **Scope:** the engineering review inside `backend/`, `frontend/`, telephony, tests and operations.
- **Verification:** 94 backend tests pass, 59% statement coverage, Ruff/Mypy/Alembic/OpenAPI clean, frontend lint/typecheck/build pass.
- **Live services:** backend readiness 200, frontend 200.

## P0 — correctness

| Item | Status | Evidence |
|---|---|---|
| Idempotent Twilio webhook by `CallSid` | Done | Unique `provider_call_sid`; existing session reused on retry; integration test repeats the webhook |
| Global DID ownership | Done | Unique `(provider, phone_e164)`; duplicate rejected across organisations; integration test |
| Callback scheduler multi-worker safety | Done | `FOR UPDATE SKIP LOCKED`; repeat scan returns zero |
| DNC cancels queued callbacks | Done | Suppression sets open/due callbacks to `canceled`, skips queued campaign members, audits and notifies; test |

## P1 — resilience, security, telephony

| Item | Status | Evidence |
|---|---|---|
| Admin panel resilience | Done | `Promise.allSettled`; one failed panel no longer blanks the console |
| Short-lived WebSocket ticket | Done | `POST /voice/sessions/{id}/ticket`; access token removed from the socket URL; ticket unit tests |
| Rate limiting | Done | Login/API/webhook fixed-window limiter with Redis and in-memory fallback; unit tests |
| No-input and max-call limits | Done | Watchdog re-prompts once and closes; configurable `VOICE_NO_INPUT_SECONDS` / `VOICE_MAX_CALL_SECONDS` |
| Metrics | Done | Prometheus `/metrics`; HTTP counters/latency; tests |
| Worker topology | Done | `python -m app.worker`; `BACKGROUND_JOBS_IN_API=false` supported |
| Consent-gated outbound | Done (operator-initiated) | `call_consents`, direction/test-call fields, allowlisted self-test, consent/quiet-hour gates, Twilio Calls adapter |
| Outbound retry | Done | Busy/no-answer status callback reopens the callback with a due time; attempts recorded |
| Outbound UI | Done | Telephony tab self-test/retailer call panel |

## P2 — verification, operations, data boundaries

| Item | Status | Evidence |
|---|---|---|
| Coverage reporting | Done | `pytest-cov`, 59% statement coverage; CI reports it |
| API load test | Done (script) | `loadtest/api_load.js`, 100 VU ramp; not a voice/provider load test |
| Callback reschedule | Done | `POST /sales/callbacks/{id}/reschedule` |
| Callback attempt history | Done | `GET /sales/callbacks/{id}/attempts` |
| Frontend browser E2E | Blocked by environment | Playwright Chromium download hit the machine's disk limit; Edge DOM smoke worked, but no automated suite was kept |
| OMS integration | Blocked on contract | No OMS API, auth or payload contract exists; not faked |
| GST calculation | Blocked on policy | No rate/scheme source; orders remain `tax_status=unresolved` |
| Distributor legal names | Blocked on source | Workbook has codes only; no invented names |
| Live inventory | Blocked on source | Snapshot remains dated; no live distributor feed |
| Unattended outbound auto-dial | Not enabled | Operator-initiated calls work; campaign pacing/consent policy still needed |

## Verification commands

```powershell
cd backend
.venv\Scripts\python.exe -m ruff check app tests scripts alembic
.venv\Scripts\python.exe -m ruff format --check app tests scripts alembic
.venv\Scripts\python.exe -m mypy app
.venv\Scripts\python.exe -m pytest -q --cov=app --cov-report=term
.venv\Scripts\alembic.exe check

cd ..\frontend
npm run lint
npm run typecheck
npm run build
```

## Honest position

The engineering P0/P1 work is complete and tested. Outbound is available as a **consent-gated, operator-initiated** path, not an unattended autodialer. The remaining P2 items are either environment-blocked (frontend browser download) or business-data contracts that cannot be invented. Those are listed above rather than papered over.
