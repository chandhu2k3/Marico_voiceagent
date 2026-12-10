# Load Test

## What this tests

`api_load.js` drives the authenticated read paths — dashboard, retailer queue, callbacks and
telephony readiness — at 100 virtual users. It validates the API, database connection pool,
rate limiter and response latency under sustained read load.

It does **not** prove 100 concurrent voice calls. That requires a public Twilio number, a
provider that allows the concurrency, and a mock voice provider or a funded Sarvam account.

## Run

```powershell
# Install k6, then from the repository root:
k6 run loadtest/api_load.js
```

Environment overrides:

```powershell
$env:BASE_URL="http://127.0.0.1:8000"
$env:EMAIL="admin@marico-demo.com"
$env:PASSWORD="MaricoDemo!2026"
k6 run loadtest/api_load.js
```

## What to watch

- `http_req_failed` below 1–2%.
- `http_req_duration` p95 below ~800 ms for these read endpoints.
- The API’s rate limiter: default `RATE_LIMIT_API_PER_MINUTE=1200` per IP. A single-machine
  k6 run can hit that; raise it for the load test or run k6 behind distinct source IPs.
- PostgreSQL connections: the default pool is intentionally small. Increase `DB_POOL_SIZE`
  before raising VUs.
- Callback scheduler and outbox worker should be separate processes for this test:
  `BACKGROUND_JOBS_IN_API=false` and `python -m app.worker`.

## Real voice concurrency

To test 100 voice sessions, add a mock `VoiceAdapter`/`LLMAdapter` that returns deterministic
audio, create 100 call sessions, and open 100 WebSocket streams. Do not point a 100-call test
at Sarvam or Twilio without confirming provider concurrency and budget first.
