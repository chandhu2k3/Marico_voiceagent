# MARICO — Intelligent Sales OS

An AI-powered General Trade sales telephony prototype. A browser-based live voice agent speaks with a retailer in their preferred Indian language, uses verified backend tools for catalogue, distributor stock, purchase history and order state, captures a structured order, reads it back and confirms it.

This repository now contains the Phase 1–2 platform foundation, a Phase 3 data foundation built from the supplied synthetic workbook, and a working Phase 6-style live voice and order demo.

> **This is a browser audio session, not a PSTN telephone call.** Real telephony, recording, LLM fine-tuning and a production OMS connection are not enabled. All retailer data is synthetic.

## What works today

| Capability | Status |
|---|---|
| PostgreSQL / Alembic baseline, auth, RBAC, audit, idempotency, outbox | Implemented |
| Workbook ingestion with file/row provenance and idempotency | Implemented |
| 100 retailers, 20 SKUs, 1,000 purchase rows, 200 inventory lines, 3 DNC entries, 19 scenarios | Imported |
| Retailer context API (profile, preferences, history, mapped distributor stock) | Implemented |
| Catalogue, pack/SKU and price APIs | Implemented |
| Draft order, line edit, stock validation, explicit confirmation, outbox event | Implemented |
| DNC suppression check before a call session | Implemented |
| Live browser voice: Sarvam Saaras STT → Sarvam-105B chat + tools → Bulbul TTS | Implemented |
| Streaming TTS over Bulbul WebSocket with browser PCM playback | Implemented (REST fallback) |
| Short-lived realtime WebSocket ticket | Implemented (no access token in the query string) |
| Inbound/outbound call direction, consent records and outbound attempts | Implemented |
| Consent-gated Twilio outbound Calls API adapter, allowlisted self-test and retry scheduling | Implemented (operator-initiated) |
| Rate limiting, Prometheus metrics and a separate background worker entrypoint | Implemented |
| Barge-in, typed interruption, live transcript, order panel, latency metrics | Implemented |
| Callback / complaint / DNC tools from the conversation | Implemented |
| Admin console: monochrome operations shell with queue, campaigns, telephony, agents, retailers, inbound, callbacks, orders, playbooks, compliance, data quality, audit | Implemented |
| Monochrome theme across the live console and admin; alert colours reserved | Implemented |
| Campaign queue: auto-advances to the next retailer when the current call ends | Implemented (browser runner) |
| Inbound DID registry linked to an agent; Twilio webhook, paced media bridge, terminal status callback and readiness check | Implemented; local bridge smoke passes (no live DID configured) |
| Callback scheduling: due queue, priority, claim, completion, dashboard "Call now" | Implemented |
| Busy-line promise: all agents busy creates a callback for about two minutes and says so | Implemented (callback created; outbound dial is not automatic) |
| Agent pool: least-loaded routing and per-agent concurrency ceiling | Implemented (database count) |
| Campaigns: callable audience, start/pause/close, next call, per-retailer outcome | Implemented (browser dialer MVP) |
| Inbound caller resolution: ANI → retailer match, duplicate review, provisional retailer | Implemented (simulated caller) |
| Barge-in: agent stops playback and listens; operator takeover pauses the agent | Implemented (browser) |
| Language selection: opening asks Hindi/English/Gujarati/Telugu; explicit switch; voice stays stable after confirmation | Implemented |
| Identity-first flow: language → identity → open discovery → recommendation/order | Implemented |
| Concurrent calls: one active call per retailer; atomic organisation cap; different retailers run in parallel | Implemented (single database) |
| In-app notifications from the outbox consumer | Implemented |
| Order revision guard and replay-safe confirmation | Implemented |
| PSTN telephony (live), recording, real OMS | Not enabled — inbound/outbound code is ready, but no live account/number is configured |
| GST calculation | Deliberately unresolved — no tax is invented |
| Shelf-stock observations | Deferred to the call workflow |

## Demo credentials

**Hosted demo:** https://marico-voiceagent.vercel.app (same credentials below).
**Hosting notes and limits:** `docs/deployment/vercel.md`.

Local and hosted synthetic demo only:

```text
Email:    admin@marico-demo.com
Password: MaricoDemo!2026
```

The password is pre-filled on the local login screen. Replace it for anything beyond the demo.

## Run it locally

Prerequisites: Docker Desktop, Python 3.11, Node 22, a Sarvam API key for live voice.

```powershell
# 1. PostgreSQL and Redis
docker compose up -d

# 2. Backend dependencies and schema
cd backend
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\alembic.exe upgrade head

# 3. Local demo organisation and admin
$env:SEED_ADMIN_PASSWORD="MaricoDemo!2026"
.venv\Scripts\python.exe scripts\seed_admin.py

# 4. Import the workbook (read-only; idempotent by SHA-256)
.venv\Scripts\python.exe scripts\import_workbook.py

# 5. Start the API with live browser voice enabled
$env:SARVAM_API_KEY="<your-key>"
$env:VOICE_ADAPTER="sarvam"
$env:LLM_ADAPTER="sarvam"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`, sign in, select **R002 Modern Kirana Store**, click **Start voice call**, allow the microphone, and speak. The typed input and scenario chips use the same agent pipeline, so the demo still works if microphone permission is unavailable.

The admin console is at `http://localhost:3000/admin` (same demo login). It manages the retailer master, creates provisional records from an inbound caller, edits fields with an audit trail, and lists orders and audit events.

## Admin console and inbound identity

The inbound resolver answers one question before the agent speaks: **whose number is this?**

1. The telephony provider sends the caller's number (ANI) and the dialled number (DID).
2. The backend normalises the number to E.164 and looks up `retailer_contacts` inside the authenticated organisation.
3. A match loads the existing retailer, and the call continues with their language, distributor and purchase brief.
4. No match → the agent asks for the store name, city and state. The resolver checks for possible duplicates by name; if any are found, creation requires explicit review. Otherwise it creates a **provisional** retailer (`verification_status=provisional`) with a generated code and links the number.
5. An operator verifies or edits the provisional record in the admin console. Every create, match, edit and DNC change writes an audit event with actor, time and before/after.

This build simulates the ANI hand-off from the admin console. The real gateway will call the same `/api/v1/sales/inbound/resolve` endpoint when the provider reports an inbound call; the console is not in the production path.

## Using a real phone number

A personal mobile number cannot be the AI's inbound line by itself: the call terminates on the phone, not on a server. The supported paths are:

| Approach | What happens | Use |
|---|---|---|
| Virtual DID from a CPaaS | Callers dial the DID; the provider streams audio to our WebSocket | Recommended for production |
| Forward personal number → DID | The carrier forwards the call to the DID; the AI answers, your phone does not ring unless you use conditional forwarding | Demo shortcut only |
| Personal number as outbound caller ID | Provider verifies the number and presents it on outbound calls | Possible, not inbound |
| SIP trunk / BYOC | Enterprise PBX integration | Later |

For India, Exotel AgentStream or Plivo Audio Streams provide bidirectional 8–16 kHz PCM over WebSocket, DTMF and hangup events. Both need an account, KYC, an allocated number and a public `wss://` endpoint. A personal number used as a demo line should be forwarded to a virtual number, not exposed as the production identity.

The exact Twilio setup, readiness checklist, call script and failure matrix are in **`docs/telephony/twilio-live-test.md`**. The admin **Telephony** tab also has a **Live wiring readiness** card backed by `GET /api/v1/telephony/readiness`.

For a local bridge check without a carrier call, start the backend with `TELEPHONY_PUBLIC_WSS_URL=ws://127.0.0.1:8000`, then run:

```powershell
backend\.venv\Scripts\python.exe backend\scripts\telephony_smoke.py --ws-base ws://127.0.0.1:8000
```

It exercises the real voice webhook, TwiML, signed media token, Twilio-shaped media WebSocket, greeting TTS and μ-law output, then confirms the call session closes. It does not dial a phone.


If the admin password was already set from an earlier run, use `backend/scripts/reset_demo_password.py` instead of reseeding.

### Voice configuration

| Environment variable | Purpose |
|---|---|
| `SARVAM_API_KEY` | Sarvam API subscription key (never commit it) |
| `VOICE_ADAPTER` / `LLM_ADAPTER` | Set to `sarvam` for live voice; defaults stay `mock` for tests |
| `SARVAM_CHAT_MODEL` | Default `sarvam-105b-conversations` (reasoning off, low latency) |
| `SARVAM_STT_MODEL` | Default `saaras:v4` |
| `SARVAM_TTS_MODEL` / `SARVAM_TTS_SPEAKER` | Default `bulbul:v3` / `shubh` |
| `VOICE_VAD_SILENCE_MS` | End-of-speech silence window, default 550 ms |
| `VOICE_VAD_THRESHOLD` | Energy VAD threshold, default 0.010; lower is more sensitive on quiet microphones and PSTN audio |
| `VOICE_NO_INPUT_SECONDS` | Silence window before a re-prompt, default 15 s |
| `VOICE_MAX_CALL_SECONDS` | Hard call duration, default 600 s |
| `VOICE_REALTIME_TICKET_TTL_SECONDS` | Browser WebSocket ticket lifetime, default 60 s |
| `VOICE_STT_AUTO_LANGUAGE` | Auto-detect the spoken language, default true |
| `VOICE_STREAMING_TTS` | Use the Bulbul WebSocket stream with PCM playback, default true |
| `VOICE_MAX_CONCURRENT_CALLS` | Organisation-wide active call cap, default 100 |
| `TELEPHONY_PUBLIC_WSS_URL` | Public `wss://` host for the Twilio media bridge |
| `TELEPHONY_PUBLIC_WEBHOOK_URL` | Public voice webhook URL used for Twilio signature validation |
| `TELEPHONY_PUBLIC_STATUS_URL` | Public status callback URL used for Twilio signature validation |
| `TELEPHONY_PUBLIC_OUTBOUND_URL` | Public TwiML URL fetched when an outbound call is answered |
| `TELEPHONY_OUTBOUND_ENABLED` | Enables the outbound Calls API path, default false |
| `TELEPHONY_OUTBOUND_TEST_ALLOWLIST` | Comma-separated operator phones allowed for self-tests |
| `OUTBOUND_MAX_ATTEMPTS` | Maximum outbound attempts per callback, default 3 |
| `OUTBOUND_RETRY_MINUTES` | Delay before a busy/no-answer retry, default 15 |
| `OUTBOUND_QUIET_START` / `OUTBOUND_QUIET_END` | Calling window in IST, default 10:00–19:00 |
| `TWILIO_ACCOUNT_SID` | Twilio account SID for the outbound Calls API |
| `TWILIO_AUTH_TOKEN` | Enables Twilio webhook signature validation and outbound API auth |
| `TWILIO_VALIDATE_SIGNATURE` | Set true in production with the auth token |
| `OUTBOX_CONSUMER_ENABLED` | Run the in-app notification consumer, default true outside tests |
| `BACKGROUND_JOBS_IN_API` | Run outbox/scheduler inside the API; set false when running `python -m app.worker` |
| `RATE_LIMIT_ENABLED` | Enable the API/login/webhook limiter, default true outside tests |
| `RATE_LIMIT_LOGIN_PER_MINUTE` | Login attempts per IP per window, default 20 |
| `RATE_LIMIT_API_PER_MINUTE` | General API requests per IP per window, default 1200 |
| `RATE_LIMIT_WEBHOOK_PER_MINUTE` | Twilio webhook requests per IP per window, default 600 |
| `CALLBACK_SCHEDULER_ENABLED` | Mark due callbacks and emit alerts, default true outside tests |
| `CALLBACK_SCHEDULER_INTERVAL_SECONDS` | Due-callback scan interval, default 15 s |

The API key is read from the backend process environment or `.env`. The browser never receives it.

## Architecture

Modular monolith, one PostgreSQL system of record, Redis for platform coordination, Next.js operator console, FastAPI API and a WebSocket voice pipeline.

```text
Browser (mic + Web Audio / typed fallback)
  │  WebSocket: PCM16 16 kHz mono, transcripts, tool events, WAV audio
  ▼
FastAPI voice session
  ├── energy VAD + pre-roll + barge-in
  ├── Sarvam Saaras STT
  ├── Sarvam-105B chat with typed tools
  ├── deterministic domain tools
  │     ├── retailer context / purchase history
  │     ├── catalogue search / pack resolution
  │     ├── distributor snapshot stock
  │     ├── draft order / set line / summary / confirm
  │     └── callback / complaint / DNC / escalation
  └── Sarvam Bulbul TTS (sentence chunks)
        │
        ▼
PostgreSQL: tenant-scoped master data, snapshots, orders, call sessions, audit, outbox
```

The LLM does not own business truth. Price, pack identity, stock availability, order totals, confirmation and suppression are deterministic backend functions. The LLM interprets language and chooses tools; it cannot bypass inventory, tax status, confirmation or DNC rules.

### Key boundaries

- `backend/app/modules/sales` — schema, services and API for retailers, catalogue, inventory, suppression, orders, callbacks/complaints.
- `backend/app/modules/voice` — Sarvam client, tool schemas/executor, conversation prompt, WebSocket session runner.
- `backend/app/api/v1/endpoints/sales.py`, `voice.py` — authenticated REST and real-time entry points.
- `frontend/src/features/sales/live-console.tsx` — retailer console, live transcript, order panel and latency readout.
- `frontend/src/features/admin/admin-console.tsx` — unified operations shell: queue, retailers, inbound resolver, callbacks, orders, playbooks, compliance, data quality and audit.
- `backend/app/modules/platform/outbox_consumer.py` — claims outbox events and projects them into the in-app notification feed.
- `backend/scripts/import_workbook.py` — read-only workbook loader with raw staging and normalized upsert.

## Safety rules implemented

- Every business row is organisation-scoped; the organisation ID comes from the authenticated user, never from workbook rows.
- The workbook is immutable; the importer records its SHA-256, size and row hashes.
- DNC retailers are suppressed by default. Starting a voice session is rejected with HTTP 409. Removal is a separate audited endpoint protected by `suppression.remove`.
- The conversation never adds an item without the retailer's pack count; a 5-litre pack is quantity 1.
- Out-of-stock and ambiguous SKU requests return structured errors; the agent must ask, not guess.
- No GST rate or inclusion assumption exists. Orders carry `tax_status="unresolved"` and no tax amount.
- Inventory is a dated snapshot (`2026-11-20`, `workbook_test`), shown in the UI as not live.
- Inbound callers are matched by phone, but speech is not trusted as master data: a new record stays `provisional` until an operator verifies it.
- A phone number can link to only one retailer per organisation; a possible duplicate must be reviewed before creating another record.
- Admin edits record before/after, actor and time; DNC changes remain a separate audited action.
- Barge-in sends a stop control and clears queued playback; late audio is discarded.
- Operator takeover pauses the agent; it cannot be used as a SIP warm transfer yet.
- One retailer can have only one active call; a second attempt returns HTTP 409. Different retailers may run concurrently.
- Organisation capacity is atomic through a PostgreSQL transaction advisory lock; the next call after the cap returns HTTP 429.
- Order confirmation rejects a stale read-back after a line change; replaying a confirmation does not duplicate the order or outbox event.
- The outbox consumer writes exactly one in-app notification per business event.
- The UI labels the channel as a live browser session, not a telephone call.
- `ALLOW_REAL_CALLS=false`, recording disabled, telephony still mock.

## Measured latency

From local WebSocket tests on 2026-12-10 with streaming TTS, and earlier 2026-12-09 runs. The displayed metric includes the VAD end-of-speech window.

| Stage | Observed |
|---|---|
| End of speech → user transcript (STT) | ~0.5–1.0 s |
| LLM turn with tools | ~0.3–1.1 s |
| TTS time to first audio chunk (streaming) | ~0.24–0.26 s |
| Simple identity / discovery turn | ~0.56–0.97 s |
| Order line turn (stock check + line write) | ~0.97 s in the streaming run |
| Confirmation turn | ~1.7–3.0 s (REST measurement; not re-run after streaming) |
| Complex / queued turns | up to ~5.7 s in earlier runs |

The <1 s target is now met for simple turns and the measured order line, but confirmation and longer read-backs still need measurement. STT remains REST with auto-detect; streaming STT is the next latency step. The UI reports measured per-turn latency rather than a fixed benchmark.

### What changed in the first optimisation pass

- **Verified retailer brief preloaded** after identity confirmation: top SKUs, lapsed SKU, preferences, purchase frequency, recommended replenishment and cross-sell, and snapshot stock. This removed 2–3 sequential context tool calls from the first turn.
- **Dynamic tool set:** `verify_identity` is omitted once verified; profile/history tools are omitted when the brief is preloaded.
- **Language-agnostic first-turn identity:** the greeting asks the identity question, and a clear first-turn affirmative confirms it in any supported language.
- **Deterministic box/carton guard:** “10 boxes” no longer becomes 10 packs. The tool set is cleared for that turn and the agent asks for sellable packs.
- **Prompted response style:** two short sentences, one question, no repeated read-back, natural Hinglish, catalogue names in Latin.
- **Parallel TTS chunks** with 45-character chunks, and a ~30-character first chunk intended to start playback sooner; the measured effect is still mixed, so it is not claimed as a latency win.
- **Honest metrics:** end-of-speech to first audio includes the VAD silence window; typed demo turns measure from pipeline start rather than queue wait.
- **Order-line stock in one round:** a successful `set_order_item` returns the stock snapshot with the line result, and `get_inventory` is withheld for that turn, removing a follow-up tool round.
- **DNC badge refresh:** the retailer list reflects active suppression entries, not only the raw workbook preference flag.

## Tests and checks

```powershell
cd backend
.venv\Scripts\python.exe -m ruff check app tests scripts alembic
.venv\Scripts\python.exe -m ruff format --check app tests scripts alembic
.venv\Scripts\python.exe -m mypy app
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\alembic.exe check

cd ..\frontend
npm run lint
npm run typecheck
npm run build
```

Current results: 94 backend tests pass, coverage 59%; Ruff, Ruff format, Mypy and Alembic check pass; frontend lint, typecheck and production build pass. The API load-test script is in `loadtest/`.

The golden edge-case set is `docs/testing/golden-set.json` (54 cases). Its structure is validated by `tests/unit/test_golden_set.py`; live voice cases are run manually. See `docs/testing/golden-edge-cases.md` for the checklist and pass criteria.

## Documents

- `about_the_project.md` — full project story, requirement-by-requirement status against the assignment brief, and honest gaps.
- `docs/reports/phase-3-readiness.md` — dataset and Phase 2 acceptance audit.
- `docs/architecture/phase-3-domain-model.md` — domain model and design rationale.
- `docs/architecture/phase-3-erd.md` — Mermaid ERD.
- `docs/architecture/phase-3-import-design.md` — ingestion lifecycle design.
- `docs/architecture/phase-3-open-decisions.md` — confirmed requirements, assumptions and open decisions.
- `docs/reports/phase-3-implementation.md` — what was implemented, deviations and measured results.
- `docs/architecture/voice-architecture.md` — real-time voice pipeline and protocol.
- `docs/architecture/telephony-provider.md` — DID registry, Twilio webhook and media bridge.
- `docs/telephony/twilio-live-test.md` — step-by-step real Twilio number test, readiness checks and failure matrix.
- `docs/telephony/twilio-number-setup.md` — how to create the Twilio account, choose a number, avoid trial restrictions and verify the number before wiring the backend.
- `docs/telephony/inbound-and-outbound.md` — number strategy, outbound Calls API design, consent/DNC/quiet-hours gates and phased implementation.
- `docs/architecture/requirements-traceability.md` — challenge requirement → implementation mapping.
- `docs/reports/assignment-status-2026-12-10.md` — assignment deliverable map, language matrix and campaign status.
- `docs/reports/engineering-review-2026-12-10.md` — senior engineering review, P0/P1 risks, gaps and prioritized backlog.
- `docs/reports/p0-p2-completion-2026-12-10.md` — what was completed from P0–P2, evidence, and the remaining external blockers.
- `loadtest/README.md` — k6 API load test and the boundary between API concurrency and real voice concurrency.
- `docs/reports/gap-analysis-2026-12-10.md` — requirement scorecard, severity-ranked gaps and next sequence.
- `docs/testing/golden-edge-cases.md` — golden edge-case checklist and acceptance criteria.
- `docs/testing/golden-set.json` — machine-readable golden cases.
- `docs/testing/llm-evals.md` — LLM behaviour eval set, runner and last 6/6 result.
- `docs/testing/inbound-demo.md` — how to demonstrate inbound, concurrency, queue categories and drafts without a carrier.
- `docs/presentation/marico-demo.md` — presentation outline and live demo script.
- `docs/presentation/MARICO_Solution_Presentation.pdf` — 5-slide submission deck (PPTX alongside).
- `docs/presentation/MARICO_Scalability_Approach.pdf` — 3-slide scalability deck (PPTX alongside).
- `docs/presentation/submission-notes.md` - upload links, GitHub steps, 5-minute narrative and Q&A.
- `docs/presentation/TPM_Architecture_Decision_Review.md` - decision register, NFR matrix, capacity maths, eval limits and panel Q&A.
- `docs/presentation/SYSTEM_DESIGN_AND_IMPLEMENTATION.md` - HLD, LLD, agent orchestration, data model, stack decisions, Docker, runbook and implementation map.
- `docs/decisions/decision-log.md` — approved decisions.

## Known limitations

- Distributor names are not present in the workbook. `distributors.name` is null with `name_status="pending_authoritative_source"`; the UI shows this instead of inventing a name. An authoritative registry is still required.
- No dialable phone numbers or named contacts exist; only `Synthetic_Contact_ID` values.
- The workbook README counts are stale (100 vs 200 inventory rows; 20 vs 19 scenarios); actual rows are authoritative.
- GST rules, live inventory, price effective-dating, shelf stock, language-code mapping and DNC effective dates remain open business decisions.
- Real telephony, recording, OMS acknowledgement and production compliance review are out of scope for this prototype.
- Streaming TTS is implemented (Bulbul WebSocket + browser PCM); STT remains REST. Confirmation and long read-back turns remain ~1.7–3.0 s. Only Hindi, English, Gujarati and Telugu have been live-verified; seven configured voices remain untested.
- Campaigns are browser dialer queues with a manual next call. There is no PSTN autodial, scheduling, quiet hours, assignment or external notification delivery.
- Concurrency admission is atomic per database with an organisation cap of 100 by default; agent routing adds a per-agent ceiling. There is no load test or provider-level queue yet; a full pool returns busy instead of overloading a runner.
- The "load balancer" is database least-active routing at admission, not an external L7 balancer. A multi-worker deployment still needs a shared admission service/Redis and provider concurrency limits.
- Callbacks are due-queued and surfaced with a due alert. **Operator-initiated outbound calls** use the consent-gated Twilio Calls API adapter; unattended auto-dial of every due callback is not enabled. The operator places a call from the Telephony outbound panel, or the API is called with `callback_id`.
- All-agents-busy handling creates a callback in about two minutes and returns a spoken promise; the outbound call is placed explicitly, not silently.
- Campaign auto-advance runs in the browser console; a true unattended PSTN campaign dialer still needs consent, quiet hours and carrier capacity.
- The outbox consumer writes an in-app feed only; WhatsApp, Slack and email delivery are not implemented.
- Human takeover pauses the browser agent but does not bridge a real human call.
- The demo password and typed scenario chips are local evaluation aids, not production security features.

