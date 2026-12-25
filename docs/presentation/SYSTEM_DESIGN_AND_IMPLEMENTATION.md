# MARICO Intelligent Sales OS — System Design & Implementation Guide

**Purpose:** presentation preparation and engineering walkthrough. This document explains how the system is designed, why each major technology was chosen, how the backend and the AI agent cooperate, and what is actually implemented versus proposed.

**Repository:** `chandhu2k3/Marico_voiceagent`
**Runtime verified:** 2026-12-13 (backend readiness `ready`, frontend HTTP 200, 94 backend tests passing)
**Companion documents:** `docs/presentation/TPM_Architecture_Decision_Review.md`, `docs/presentation/MARICO_Solution_Presentation.pdf`, `docs/presentation/MARICO_Scalability_Approach.pdf`

---

## 0. Reading guide and status labels

| Label | Meaning |
|---|---|
| **Implemented** | In the code, exercised by tests or a repeated local run. |
| **Implemented, not live-tested** | Code and local smoke exist; no live carrier account executed it. |
| **Configured, not verified** | Present in settings/catalogue; not exercised end to end. |
| **Proposed** | Required for production; explicitly not built. |
| **Blocked** | Needs a contract, policy or authoritative data source. |

Short version of the architecture:

> A **Next.js operator console** talks to a **FastAPI modular monolith**. A **persistent WebSocket** carries browser audio into a **server-side voice runner**, which calls **Sarvam** for STT, chat and TTS. The LLM only selects typed tools; every price, pack, stock, total, confirmation and suppression decision is made by **deterministic backend services** over **PostgreSQL**. Side effects leave through a **transactional outbox**, consumed by an in-process loop or a separate **worker**.

---

## 1. One-page architecture summary

### 1.1 The product in one paragraph

The agent runs a General Trade sales conversation: it asks the retailer's language, confirms identity, asks an open discovery question, uses verified purchase history and the mapped distributor's dated stock snapshot, captures sellable pack quantities, reads back a canonical summary, obtains an explicit confirmation, and writes a structured order with audit and outbox evidence. If stock, GST or the OMS contract is missing, the system says so instead of inventing it.

### 1.2 Four planes

| Plane | Components | Responsibility |
|---|---|---|
| **Experience** | Next.js app, live console, admin console | Operator workflow, audio capture/playback, queue/campaigns/orders/audit views |
| **Conversation** | WebSocket gateway, voice runner, Sarvam client, agent loop, tools | Turn-taking, language, STT/LLM/TTS, barge-in, tool selection |
| **Domain** | Modular monolith services and models | Retailer, catalogue, inventory snapshot, orders, confirmation, DNC, callbacks, campaigns |
| **Data and operations** | PostgreSQL, Redis, outbox, worker, metrics, audit | Durable truth, rate limiting, async delivery, observability |

### 1.3 Non-negotiable invariants

1. The LLM never writes to the database and never sets price, pack identity, stock, totals, confirmation or DNC.
2. Order, items, audit and outbox are written in one transaction.
3. A confirmation binds to a canonical summary hash; a stale read-back is rejected.
4. DNC fails closed; consent gates outbound calling.
5. Inventory is a dated snapshot, never described as live.
6. No GST amount is invented; `tax_status` stays `unresolved`.
7. Every critical action is auditable; side effects are replay-safe.
8. If a provider fails, the system returns an honest error, a callback or an escalation — never a fake success.

---

## 2. Technology stack and why

### 2.1 Versions actually in use

| Area | Technology | Version / detail |
|---|---|---|
| Language (backend) | Python | `>=3.11,<3.13` |
| API | FastAPI | `>=0.166,<1.0` |
| ORM | SQLAlchemy 2 async + asyncpg | `>=2.1,<2.2` |
| Validation/config | Pydantic v2 + pydantic-settings | `>=2.14` |
| Migrations | Alembic | 12 revisions |
| Database | PostgreSQL | 16 (Docker image `postgres:16-alpine`) |
| Cache/limits | Redis | 7 (Docker image `redis:7-alpine`) |
| Voice/AI | Sarvam | Saaras v4 STT, `sarvam-105b-conversations`, Bulbul v3 TTS |
| Telephony | Twilio | Media Streams inbound, Calls API outbound |
| Frontend | Next.js 16 / React 19 / TypeScript | App Router, Tailwind 4 |
| API client | `openapi-fetch` + `openapi-typescript` | Generated from `contracts/openapi.json` |
| Metrics | Prometheus client | `/metrics` |
| Auth | PyJWT + Argon2id | 15-min access, 7-day refresh |
| Tests | pytest + pytest-asyncio + coverage | 94 tests |
| Quality | Ruff, Mypy (strict), ESLint, `tsc` | CI workflow |
| Packaging | Docker / Docker Compose | App Dockerfiles + dependency compose |

### 2.2 Stack decisions

| Layer | Choice | Why it was chosen | Alternative rejected | Cost / trade-off |
|---|---|---|---|---|
| **API** | FastAPI | One async process serves REST and WebSocket; Pydantic gives typed request/response contracts; OpenAPI is generated automatically | Django/DRF (heavier, sync-first), Flask (no native async/WS) | Async discipline required; blocking calls must be avoided |
| **ORM** | SQLAlchemy 2 async | Explicit transactions, typed models, relationship loading, PostgreSQL-specific features (`SKIP LOCKED`, advisory locks) | Raw SQL everywhere (fast but error-prone), Django ORM (framework lock-in) | More boilerplate; async session lifecycle must be handled carefully |
| **Database** | PostgreSQL 16 | ACID order truth, JSONB transcripts/metrics, partial/unique indexes, `FOR UPDATE SKIP LOCKED`, advisory locks | MongoDB (weak multi-document order guarantees), SQLite (single-writer) | Single-primary failure domain in the prototype |
| **Migrations** | Alembic | Reviewable schema history; CI checks for drift | Auto-create tables at startup | Migration discipline; 12 revisions to maintain |
| **Cache** | Redis 7 | Shared fixed-window rate-limit counters across API workers; in-memory fallback if Redis is down | In-process only (does not coordinate workers) | Redis is not a queue or session store in the current code |
| **Voice** | Sarvam | Strong Indic STT/TTS coverage, streaming TTS, one vendor for STT/LLM/TTS reduces integration surface | OpenAI/Google/Azure (weaker Indic voice coverage or higher latency), local models (ops burden) | Vendor dependency; live quality varies by accent |
| **Telephony** | Twilio | Media Streams gives bidirectional audio over WebSocket; Calls API gives outbound status callbacks | Plivo/Exotel (India-friendly, adapters not built yet) | Trial accounts strip `<Stream>`; a paid account/DID is required |
| **Frontend** | Next.js 16 + React 19 + TypeScript | One console for live call, queue, campaigns, orders and audit; typed API client; server/client separation | Plain React SPA (more wiring), server-rendered templates (poor live interaction) | Two large client components; no component test suite yet |
| **API client** | `openapi-fetch` + generated schema | The frontend cannot silently drift from the backend contract | Hand-written fetch wrappers | Regeneration step after API changes |
| **Auth** | JWT + Argon2id + rotating refresh | Short-lived access token, revocable refresh, no server session store; permission codes isolate RBAC | Session cookies (needs shared session store), OAuth-only (no IdP selected) | No SSO yet; local accounts until enterprise identity is chosen |
| **Observability** | Prometheus + structured logs + audit | HTTP, tool and provider metrics; request IDs; append-only audit | Full APM vendor (cost, setup) | No traces, p95 SLOs or error budgets yet |
| **Testing** | pytest + integration tests against PostgreSQL | Real database behaviour for locks, outbox, idempotency and orders | Mock-only tests (miss concurrency bugs) | Integration tests are slower; 59% coverage reported, not 100% |
| **Packaging** | Docker for Postgres/Redis; Dockerfiles for app images | Reproducible dependency versions and volumes; app images available for deployment | Host-installed Postgres/Redis (drift between machines) | Compose currently runs dependencies only; app runs on host for fast reload |

### 2.3 Why Docker, specifically

Docker is used for the **stateful dependencies**, not to hide the application:

- `docker-compose.yml` runs **PostgreSQL 16** and **Redis 7** with pinned image tags, health checks and named volumes (`postgres_data`, `redis_data`).
- Named volumes mean the imported workbook, seeded admin and orders survive a container restart. That is why the workbook was already imported on the second run.
- The app itself runs on the host (`uvicorn`, `next dev`) for fast reload and direct debugging. `backend/Dockerfile` and `frontend/Dockerfile` exist to package the app, but Compose does not currently build them.
- The alternative — installing PostgreSQL and Redis directly on every machine — creates version drift and makes “works on my machine” bugs likely.

Docker does **not** provide production orchestration here. There is no Kubernetes, no managed HA, no multi-region. It is a local reproducibility tool.

### 2.4 Why not the usual “enterprise” pieces

| Not used | Why not | What exists instead |
|---|---|---|
| Microservices | Distributed transactions around orders and confirmation before boundaries are proven | Modular monolith with explicit modules and separate processes |
| Celery / RabbitMQ / Kafka | Adds a broker and operational surface before volume demands it | PostgreSQL outbox with `SKIP LOCKED`, retries, terminal failures; separate worker entrypoint |
| Redis as a queue/session store | Would add a second source of session truth | Database state; Redis only for rate-limit counters today |
| LangChain / agent framework | The tool surface is small and typed; a custom loop is easier to audit and test | Explicit tool schemas + `run_agent_turn` loop |
| Kubernetes | No production cluster or SLO yet | Docker Compose for local dependencies; Dockerfiles for packaging |
| Vector database / RAG | The retailer context is structured SQL, not documents | Deterministic `retailer_brief` and typed tools |
| Speech-to-speech model | Requires a different provider contract and raises audit risk | Cascaded STT → LLM/tools → TTS with streaming TTS |

---

## 3. High-level design (HLD)

### 3.1 System context

```mermaid
flowchart LR
    Operator[Operator / sales manager] -->|HTTPS| Web[Next.js console]
    Retailer[Retailer] -->|Speech| Browser[Browser mic]
    Retailer -.->|PSTN, not live| Twilio[Twilio DID]
    Browser -->|WSS audio + events| API[FastAPI API]
    Web -->|REST + WS ticket| API
    Twilio -->|Webhook + media WSS| API
    API -->|STT / chat / TTS| Sarvam[Sarvam]
    API -->|SQL| PG[(PostgreSQL)]
    API -->|rate limits| Redis[(Redis)]
    API -->|outbound calls| Twilio
    Worker[Background worker] -->|outbox + callbacks| PG
    API -.->|OMS contract missing| OMS[OMS / ERP]
```

### 3.2 Container and process view

```mermaid
flowchart TB
    subgraph Client
        Next[Next.js 16 console]
        Mic[AudioContext mic + playback]
    end

    subgraph Backend
        API[FastAPI API<br/>REST, webhooks, WebSocket]
        Runner[VoiceSessionRunner<br/>one per call]
        Agent[run_agent_turn<br/>tool-calling loop]
        Tools[execute_tool<br/>14 typed tools]
        Services[Domain services<br/>sales, identity, platform]
        Worker[app.worker<br/>outbox consumer + callback scheduler]
    end

    subgraph Data
        PG[(PostgreSQL 16)]
        Redis[(Redis 7)]
    end

    subgraph External
        Sarvam[Sarvam STT / LLM / TTS]
        Twilio[Twilio Media Streams / Calls]
    end

    Next --> API
    Mic --> Runner
    API --> Runner
    Runner --> Agent --> Tools --> Services --> PG
    Agent --> Sarvam
    Runner --> Sarvam
    API --> Redis
    Worker --> PG
    API --> Twilio
```

### 3.3 Backend module map

| Module | Owns | Key files |
|---|---|---|
| `identity` | organisations, users, roles, permissions, refresh tokens | `models.py`, `security.py`, `service.py` |
| `sales` | retailers, contacts, preferences, catalogue, packs, purchase history, inventory snapshots, orders, callbacks, complaints, campaigns, agents, telephony numbers, consents, outbound attempts | `models.py`, `schemas.py`, `service.py`, `callback_scheduler.py` |
| `voice` | Sarvam client, turn orchestration, tools, streaming TTS, realtime tickets, session runner | `agent.py`, `runner.py`, `tools.py`, `client.py`, `streaming.py`, `tickets.py` |
| `telephony` | Twilio media conversion, outbound Calls API, signature/media tokens | `media.py`, `outbound.py`, `security.py` |
| `platform` | idempotency keys, outbox, outbox consumer, notifications | `idempotency.py`, `outbox.py`, `outbox_consumer.py`, `notifications.py` |
| `audit` | append-only audit events | `models.py`, `service.py` |
| `ai_eval` | (design only; evals live in scripts and docs) | — |
| `ingestion` | workbook import scripts and provenance tables | `backend/scripts/import_workbook.py`, `import_batches`, `import_rows` |

### 3.4 Three request paths

| Path | Entry | Flow |
|---|---|---|
| **Operator REST** | Next.js → `/api/v1/*` | JWT auth → permission check → service → PostgreSQL → response |
| **Browser voice** | `/api/v1/voice/sessions` → ticket → `WS /voice/sessions/{id}/stream` | Admission → runner → VAD/STT → agent/tools → TTS chunks |
| **Telephony** | `POST /api/v1/telephony/twilio/voice` → TwiML → `WS /telephony/twilio/stream` | DID resolve → DNC/capacity → session → μ-law bridge → same runner |

### 3.5 Data ownership

| Store | Owns | Not used for |
|---|---|---|
| PostgreSQL | Orders, order items, retailer master, catalogue, snapshots, call sessions, transcripts, audit, outbox, idempotency, callbacks, campaigns, agents, DIDs | Ephemeral rate counters |
| Redis | Fixed-window rate-limit counters (with in-memory fallback) | Durable queue, session truth |
| Browser memory | Current audio buffers and UI state | Business truth |
| Sarvam | Ephemeral STT/LLM/TTS processing | Storage of record |

### 3.6 Trust boundaries

1. **Browser → backend:** JWT for REST; a 60-second single-session ticket for WebSocket; audio is untrusted input.
2. **Telephony → backend:** optional Twilio signature validation; signed short-lived media token; DID must exist and be active.
3. **Backend → providers:** secrets stay server-side; provider responses are validated before use.
4. **Tenant boundary:** `organization_id` comes from the authenticated principal, never from request data.
5. **LLM → domain:** the model can only request tools; it cannot execute SQL or write directly.

### 3.7 Scale units

| Tier | Scales by | Current prototype |
|---|---|---|
| Next.js | Replicas behind a load balancer | One dev server |
| FastAPI | Stateless replicas | One process |
| Voice runner | One per call; horizontal | In-process per WebSocket |
| Worker | Horizontal, `SKIP LOCKED` claims | One worker entrypoint (or in-API loop) |
| PostgreSQL | Vertical → read replicas → partitions | One instance |
| Redis | HA | One instance |
| Providers | Contractual concurrency | Not load-tested |

---

## 4. Process model and startup

### 4.1 Local startup sequence

```text
docker compose up -d                  # PostgreSQL 16 + Redis 7, health-checked, named volumes
cd backend
alembic upgrade head                  # 12 revisions
python scripts/seed_admin.py          # organisation + admin + roles/permissions
python scripts/import_workbook.py     # idempotent by workbook SHA-256
uvicorn app.main:app --port 8000      # API + in-process outbox/callback loops
cd ../frontend
npm run dev                           # Next.js on :3000
```

The current machine was started this way. The workbook import reported “already imported as batch …”, which is the idempotency guard working.

### 4.2 API lifespan

`backend/app/main.py` creates, on startup:

1. SQLAlchemy async engine and session factory.
2. Redis client (rate limiting).
3. Readiness checker (PostgreSQL + Redis).
4. Outbox consumer task, if `BACKGROUND_JOBS_IN_API=true` and not test.
5. Callback scheduler task under the same condition.

On shutdown it cancels both tasks, closes Redis and disposes the engine.

Middleware order:

1. CORS (explicit origins, `Authorization`, `Idempotency-Key`, `X-Request-ID`).
2. Request context: request ID, process time, structured logging.
3. Rate limiting, unless `APP_ENV=test`.

### 4.3 Worker process

`backend/app/worker.py` starts the same two loops without the API:

- outbox consumer (`run_outbox_consumer`) with `worker_id="worker"`;
- callback scheduler (`run_callback_scheduler`).

This is the horizontal scaling seam: set `BACKGROUND_JOBS_IN_API=false` and run N API replicas plus one or more workers.

### 4.4 Frontend

- `frontend/src/app/page.tsx` renders the live sales console.
- `frontend/src/app/admin/page.tsx` renders the operations shell.
- `frontend/src/lib/api/client.ts` creates a typed `openapi-fetch` client pointed at `NEXT_PUBLIC_API_BASE_URL` (default `http://127.0.0.1:8000`).
- No server-side session. The browser stores the access and refresh tokens in `localStorage` (`marico_access`, `marico_refresh`) and calls the API directly. This is a demo trade-off; production should prefer httpOnly cookies or a backend-for-frontend to reduce XSS exposure.

### 4.5 Docker roles

| Container | Role | Persistence |
|---|---|---|
| `marico-db-1` | PostgreSQL 16, `marico` database | `postgres_data` volume |
| `marico-redis-1` | Redis 7, append-only | `redis_data` volume |
| Backend image | `python:3.11-slim`, installs `pyproject.toml`, runs uvicorn | Not started by Compose |
| Frontend image | Multi-stage Node 22 build, Next standalone | Not started by Compose |

---

## 5. Agentic orchestration

### 5.1 What “agentic” means here

This is **tool-using orchestration**, not an autonomous planner. On each turn:

1. The backend assembles a system prompt from deterministic state.
2. The LLM chooses zero or more typed tools.
3. The backend executes each tool against domain services.
4. Tool results are appended to the message history.
5. The loop repeats until the model returns text (maximum 8 iterations).

There is no LangChain, no agent framework, no free-form code execution, and no database access from the model. The loop lives in `backend/app/modules/voice/agent.py::run_agent_turn`.

### 5.2 Prompt layers

| Layer | Source | Example content |
|---|---|---|
| Base persona and rules | `system_prompt(ctx, extra)` | “You are Riya…”, business rules, sales flow, tool discipline |
| Verified retailer brief | `retailer_brief()` via `_preload_brief()` | top SKUs, lapsed SKU, preferences, recommendations, snapshot stock |
| Turn state | `TurnContext` | language, identity, order state, last inventory, confirmation status |
| Runtime notes | `process_user_text()` | “identity is now verified”, “retailer chose Telugu”, “switch language now” |
| History | last 16 messages | prior user/assistant/tool turns |
| Current user turn | STT transcript or typed text | retailer utterance |

The prompt is deliberately specific about pack semantics, snapshot stock, billing price, unresolved GST, explicit confirmation and DNC. The same rules are enforced in code, not only in the prompt.

### 5.3 Tool catalogue (14 tools)

| Tool | Purpose | Gate |
|---|---|---|
| `verify_identity` | Record identity confirmation | Identity not yet verified |
| `get_retailer_profile` | Profile, distributor, preferences | Removed once the brief is preloaded |
| `get_purchase_history` | Historical purchases | Removed once the brief is preloaded |
| `search_products` | Catalogue lookup | Language confirmed |
| `get_inventory` | Snapshot stock for a SKU | Language confirmed |
| `set_order_item` | Set absolute pack count; 0 removes | Identity verified |
| `remove_order_item` | Remove a line | Identity verified |
| `get_order_summary` | Current authoritative order | Identity verified |
| `confirm_order` | Bind confirmation to summary hash | Identity verified + explicit confirmation |
| `record_callback` | Queue a callback with parsed due time | Language confirmed |
| `record_complaint` | Record complaint and escalate | Language confirmed |
| `mark_do_not_call` | Add suppression | Language confirmed |
| `escalate_to_human` | Create escalation path | Language confirmed |
| `end_call` | Close the session | Language confirmed |

Tool schemas are defined once in `TOOL_SCHEMAS` (`tools.py`) and passed to Sarvam as OpenAI-compatible function definitions.

### 5.4 Turn orchestration

```mermaid
sequenceDiagram
    participant B as Browser
    participant R as VoiceSessionRunner
    participant S as Sarvam
    participant A as run_agent_turn
    participant T as execute_tool
    participant D as PostgreSQL

    B->>R: 100 ms PCM frame
    R->>R: VAD finalises utterance
    R->>S: STT (REST WAV, auto language)
    S-->>R: transcript + language_code
    R->>A: text, context, history, system note
    A->>S: chat(messages, tool schemas)
    S-->>A: tool_calls
    A->>T: execute_tool(name, args)
    T->>D: domain service (validate, write)
    D-->>T: result
    T-->>A: JSON result
    A->>S: chat(messages + tool result)
    S-->>A: final assistant text
    A-->>R: reply + used messages
    R->>R: identity/discovery guards
    R->>S: TTS (Bulbul WebSocket, PCM chunks)
    S-->>R: audio chunks
    R->>B: transcript, tool events, audio_pcm, metrics
```

### 5.5 Deterministic guards around the LLM

These are the parts that make the agent safe. They are code, not prompt suggestions.

| Guard | Where | Behaviour |
|---|---|---|
| Language not confirmed | `run_agent_turn` | No tools are available until the retailer answers the language question. |
| Identity not verified | `run_agent_turn` | Order tools (`set_order_item`, `remove_order_item`, `get_order_summary`, `confirm_order`) are removed. |
| Brief already preloaded | `run_agent_turn` | `get_retailer_profile` and `get_purchase_history` are removed to avoid redundant tool rounds. |
| Box/carton without packs | `_is_box_quantity_without_packs` | All tools withheld for the turn; deterministic fallback asks how many sellable packs; server guard blocks `set_order_item`. |
| Order intent | `looks_like_order_intent` + `order_hints` | First model call is forced to `set_order_item`; parsed pack size and quantity override model guesses; SKU leakage is stripped. |
| Confirmation | `looks_like_confirmation` + `last_assistant_asks_confirmation` | First call is forced to `confirm_order` with the retailer's words. |
| Identity fallback | `_looks_like_identity_confirmation` | A clear affirmative confirms identity without waiting for the model; a different store name is rejected. |
| Discovery override | `process_user_text` | After identity, the next reply is replaced with a deterministic open discovery question, so the model cannot jump to a product. |
| Identity-loop guard | `_reply_asks_identity` | If the model asks for identity after verification, a deterministic fallback replaces the reply. |
| Stock tool dedupe | `run_agent_turn` | After a line result includes stock, `get_inventory` is removed for that turn. |
| Reply-script guard | `reply_matches_language` + `enforce_reply_language` | A reply in the wrong script is rewritten once; English never returns an Indic-script reply. |
| End-call handling | `TurnContext.end_requested` | The loop stops and the session closes. |

### 5.6 Language state machine

```text
greeting (stored language)
  → asks: Hindi / English / Gujarati / Telugu
  → retailer answer
  → resolve_language_choice(text, stt_language, confirmed)
      ├─ explicit language name (aliases, Indic scripts)
      ├─ STT-detected language
      └─ script detection for typed input
  → language_confirmed = true
  → TTS language updated
  → later explicit request switches again
  → switch stays stable after confirmation
```

Supported TTS voices: Hindi, English, Telugu, Tamil, Gujarati, Marathi, Kannada, Malayalam, Bengali, Punjabi, Odia. Saaras can transcribe more, but the agent does not claim a voice Bulbul cannot synthesise. The system prompt explicitly forbids saying “only Hindi and English”.

**Language enforcement (added after live language-drift failures):**

- The language directive is placed **after** the conversation history and immediately before the current user turn, so 16 turns of the old language cannot outvote it.
- The directive names the selected language and script and says explicitly: do not mirror the previous language.
- If a turn names more than one language, the **last** named language wins: “still in Gujarati, please speak English” selects English.
- Script detection counts characters per block and ignores the shared Devanagari danda (`।`, U+0964). Bengali, Gujarati and Telugu sentences that use the danda are no longer misread as Hindi.
- After generation, `reply_matches_language()` checks the script. English must contain no Indic script. For Bengali, Gujarati, Telugu, Tamil and the other Indic voices, a full English reply is treated as a language regression; Hinglish remains valid for Hindi and Marathi, and short Latin-only product strings are allowed.
- If the reply is in the wrong script, `enforce_reply_language()` makes up to two rewrite calls that preserve facts, numbers and product names. If both fail, it returns a short English recovery line rather than text in the wrong script.
- The corrected text replaces the draft in history, so the next turn does not learn the wrong-language version.
- The deterministic post-identity discovery question exists for all 11 supported voices, so it cannot fall back to English for a Bengali/Gujarati/Telugu session.



### 5.7 Identity and the verified brief

Identity is a two-part gate:

1. **Deterministic:** `_looks_like_identity_confirmation` accepts a clear affirmative only if the last assistant turn asked about identity/store, or the retailer's name tokens match. A different store name is rejected.
2. **Model tool:** `verify_identity` records the result; order tools remain hidden until the gate opens.

On verification, `_preload_brief()` calls `retailer_brief()` once and injects:

- retailer segment/outlet and synthetic monthly sales estimate;
- preferred calling window, brands, purchase frequency, typical order value;
- last order date and days since;
- top three SKUs by average monthly packs, with last quantity and snapshot stock;
- one replenishment recommendation and one cross-sell candidate with stock;
- lapsed SKU if the purchase frequency is exceeded;
- snapshot date with the explicit “not live” label.

This removes 2–3 sequential LLM/tool rounds and gives the model verified reasons, not guesses.

### 5.8 Order capture and confirmation

```text
retailer: “Parachute 500 ml ke 12 pack chahiye”
  → looks_like_order_intent = true
  → order_hints extracts pack_size=500 ml, quantity_packs=12
  → first LLM call forced to set_order_item
  → tool validates pack identity, distributor, snapshot stock
  → order line written with billing price
  → tool result includes available stock
  → model acknowledges and asks one next-step question

retailer: “Haan, confirm kar dijiye”
  → looks_like_confirmation = true
  → last assistant asked for confirmation
  → first LLM call forced to confirm_order
  → backend recomputes summary_hash
  → mismatch → 409 order_changed_requires_readback
  → match → status=confirmed, confirmation_text, confirmed_at
  → audit event + order.confirmed outbox event in the same transaction
```

A repeat confirmation returns the existing confirmed order without a second outbox event.

### 5.9 Barge-in, typed interruption and takeover

- Server VAD detects speech energy while the agent is speaking (`RMS ≥ 0.010`).
- `begin_barge_in()` sets `cancel_speaking`, sends `{"type":"control","action":"stop_audio","turn_id":N}`, closes the streaming TTS socket, and sets state to `listening`.
- The browser clears scheduled PCM sources, pauses the current WAV element, revokes queued WAV blobs, and sets `activeTurn = -1`.
- Typed input during playback calls the same local reset and sends `barge_in` before the text, so it does not wait for the server round trip.
- Every `state=speaking` and audio event carries a `turn_id`. The browser drops audio whose `turn_id` is not the active turn, so late chunks from the interrupted reply cannot be appended behind the new answer.
- The next turn awaits the pending `stop_audio` flush before it speaks, removing the race where a new reply starts before the old audio is cancelled.
- The new utterance becomes the next turn; the interrupted answer is not resumed.
- Typed input during playback triggers the same path before queueing.
- The browser also has a client-side barge detector: two frames above RMS `0.055` while speaking.
- Operator `takeover` sets `state=human`, ignores retailer turns, and records `outcome=transferred` if the call ends.

### 5.10 Streaming TTS and fallback

- `SarvamTTSStream` keeps a Bulbul WebSocket open for the call.
- Audio is `linear16`, 16 kHz; the browser schedules PCM buffers through `AudioContext`.
- The streaming path sends the reply text to Bulbul and forwards PCM chunks in order as they arrive; there is no parallel chunk synthesis on this path.
- If the socket fails, `speak()` falls back to `_speak_rest()`: the reply is split into ~45-character chunks with a ~30-character first chunk, synthesised with a concurrency limit of three, and sent as WAV in order.
- On barge-in, the server closes the socket and sends `stop_audio`.
- STT is still REST; streaming STT is **not** implemented.

Measured locally: TTS first chunk 238–259 ms; simple turn to first audio 557–965 ms; order/confirmation turns 1.7–3.0 s.

### 5.11 Tool execution and error semantics

`execute_tool` validates tool name and context, then `_execute` calls the sales service. Results are JSON:

- success: `{"ok": true, ...}` with data such as `order`, `stock`, `available_packs`;
- domain refusal: `{"ok": false, "error": "...", "message": "..."}` (for example `identity_not_verified`, `insufficient_stock`, `product_ambiguous`);
- provider failure: the runner emits an honest error; the agent can offer a callback.

The model sees the error and must respond truthfully. The backend never converts a failure into a synthetic success.

### 5.12 Memory and context

- No vector database or long-term agent memory.
- Per call: `TurnContext` (language, identity, order id, last inventory, confirmation flags), `history` (last 24 messages, last 16 sent to the model), and `transcript`.
- Across calls: retailer profile, purchase history and inventory snapshots are read from PostgreSQL, not from model memory.
- Transcript and per-turn metrics are persisted in `call_sessions` at the end of the call.

### 5.13 What this is not

- Not a fully autonomous dialer; an operator starts the session.
- Not a speech-to-speech model; it is a cascaded pipeline.
- Not a RAG system; context is structured SQL.
- Not a multi-agent system; one agent, one tool loop per call.
- Not a production OMS integration; the OMS edge is a stub.

---

## 6. Low-level design (LLD)

### 6.1 Voice session creation

```mermaid
sequenceDiagram
    participant O as Operator
    participant UI as Next.js
    participant API as FastAPI
    participant DB as PostgreSQL
    participant S as Sarvam

    O->>UI: Start voice call (retailer R002)
    UI->>API: POST /api/v1/voice/sessions
    API->>DB: create_call_session (DNC, admission lock, capacity, one active/retailer)
    API->>S: generate_greeting()
    S-->>API: greeting text
    API->>DB: store greeting, commit
    API-->>UI: session_id, greeting, retailer, disclaimer
    UI->>API: POST /voice/sessions/{id}/ticket
    API-->>UI: 60-second ticket
    UI->>API: WS /voice/sessions/{id}/stream?ticket=...
    API->>API: validate ticket, tenant, session active
    API-->>UI: ready + state
```

Admission is atomic (`create_call_session`):

1. Load retailer and check active suppression → `409 retailer_suppressed`.
2. Take `pg_advisory_xact_lock` keyed by organisation.
3. Mark active sessions older than 30 minutes as `abandoned`.
4. Count active sessions; exceed `VOICE_MAX_CONCURRENT_CALLS` (100) → `429 call_capacity_reached`.
5. If an agent is assigned, enforce its `max_concurrent_calls` (default 10) → `429 agent_capacity_reached`.
6. Reject a second active call for the same retailer → `409 call_in_progress`.
7. Insert the session.

### 6.2 Audio pipeline

**Browser path:**

```text
getUserMedia (echo cancellation, noise suppression, AGC)
  → AudioContext ScriptProcessor 2048
  → downsample to 16 kHz
  → Int16 PCM, 1600 samples (100 ms) per frame
  → WebSocket binary
  → server VAD (pre-roll 300 ms, min utterance 450 ms, silence 550 ms, max 20 s)
  → WAV → Sarvam STT (REST, language unknown)
```

**Playback path:**

- Streaming TTS: base64 PCM chunks (`audio_pcm`) → `AudioContext.createBufferSource` scheduled back-to-back.
- REST fallback: base64 WAV (`audio`) → `Audio` element queue.
- Both paths carry `turn_id`. On barge-in, `stop_audio` pauses the current WAV element, revokes queued blobs, stops scheduled PCM sources, and marks the active turn as stale. Late chunks from that turn are dropped.
- Typed input stops the same queues locally before sending the text, so the old answer does not keep playing while the new one is generated.
- `state=listening` means the server has **sent** all chunks, not that the browser has **played** them. The client keeps barge detection active while `hasPendingAudio()` is true, and a playback epoch prevents an in-flight `audio.play()` promise from starting a chunk after a reset.

**Twilio path (`TwilioMediaAdapter`):**

- inbound: μ-law 8 kHz → PCM16 16 kHz → same VAD/STT pipeline;
- outbound: PCM16 16 kHz → μ-law 8 kHz, 160-byte frames paced at 20 ms;
- `stop_audio` drains the frame queue and sends Twilio `clear` immediately;
- capped buffers and a separate sender task prevent barge-in from waiting behind a long read-back.

### 6.3 Turn timing

Recorded per turn in `call_sessions.metrics` and sent to the UI:

| Metric | Start | End |
|---|---|---|
| `stt_ms` | STT request | transcript |
| `llm_ms` | agent loop start | final text |
| `tts_first_chunk_ms` | TTS request | first audio chunk |
| `speech_end_to_first_audio_ms` | last speech frame / typed pipeline start | first audio chunk |

This is why the demo can show honest latency instead of claiming a benchmark.

### 6.4 Concurrency and agent routing

- **One active call per retailer.** Different retailers run in parallel.
- **Organisation admission cap** is an atomic database guard, not a load-tested guarantee.
- **Agent pool:** a telephony number can map to one agent; otherwise `least_loaded_agent()` chooses the active agent with the fewest active sessions under its ceiling, breaking ties by `last_assigned_at` and code.
- **Full pool:** Twilio returns a busy message and `schedule_busy_callback()` creates a priority callback in about two minutes.
- **One DID is not one call:** each provider leg gets its own runner, transcript, order context and TTS queue.

This is application-level, database-backed load balancing. There is no external L7 balancer, weighted routing, or tested 100-call carrier guarantee.

### 6.5 Order lifecycle

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> draft: set / remove line
    draft --> confirmed: explicit confirmation + matching hash
    confirmed --> confirmed: replay returns same order
    draft --> abandoned: session ends without confirmation
    confirmed --> [*]
```

Current schema is a stable `orders` row plus `order_items`; it is not an immutable revision ledger.

Key functions in `sales/service.py`:

| Function | Responsibility |
|---|---|
| `create_draft_order` | Retailer must have a distributor; creates `MRO-YYYYMMDD-XXXXXX` |
| `resolve_pack` | Pack identity by SKU, product words, pack size |
| `available_packs` | Latest snapshot line's available packs (no reservation deduction; soft reservations are design only) |
| `set_order_item` | Absolute pack quantity, stock validation, billing price, recalculate |
| `remove_order_item` | Remove line, recalculate |
| `order_summary` | Canonical persisted summary |
| `summary_hash` | SHA-256 over retailer, distributor, sorted pack/qty/price |
| `confirm_order` | Hash check, status, confirmation text/time, audit, outbox |

**Confirmation evidence today:** revision is not modelled; the evidence is the order id, canonical hash, confirmation text, timestamp, actor and session. A stale hash is rejected with `409 order_changed_requires_readback`. Immutable revisions and a transcript-turn foreign key are the accepted design in ADR 0003, not current schema.

### 6.6 Outbox and idempotency

**Outbox (`platform/outbox.py`):**

- `enqueue()` writes an `outbox_events` row in the same transaction as the business mutation.
- `claim_batch()` selects pending, due rows with `FOR UPDATE SKIP LOCKED`, marks `processing`, increments attempts, records worker/time.
- Uses the **database clock** (`select(func.now())`) to avoid app/DB skew.
- `mark_failed()` applies bounded exponential backoff; after `OUTBOX_MAX_ATTEMPTS` it becomes `failed` (the terminal/dead-letter state).
- Stale `processing` rows are reclaimed after `OUTBOX_RECLAIM_AFTER_SECONDS`.
- `outbox_consumer.py` projects events into `notifications` exactly once per event.

**Idempotency (`platform/idempotency.py`):**

- Unique key on `(organization_id, scope, idempotency_key)`.
- Stores request fingerprint and the replayable response.
- Same key + same payload + completed → replay with `Idempotency-Replayed: true`.
- Same key + different payload → `409 idempotency_conflict`.
- Same key still in progress → `409 idempotency_in_progress`.
- Expired key → treated as new.
- Wired to admin user creation today; order confirmation has its own replay-safe path (already confirmed → return the order, no duplicate event).
- Provider webhooks deduplicate by carrier `CallSid`.

### 6.7 Callbacks, complaints and campaigns

- Callback due times are parsed from phrases (“in 2 minutes”, “5 pm”, “tomorrow 10 am”).
- `mark_due_callbacks()` claims due rows with `SKIP LOCKED`, emits notifications.
- Claim assigns the least-loaded active agent; complete, reschedule and attempt history are API operations.
- Starting a call with `callback_id` attaches and later completes it.
- DNC suppression cancels open/due callbacks and skips queued campaign members.
- Campaigns are **browser-dialer queues**: audience from callable retailers, start/pause/close, next member, member outcome. No unattended PSTN autodialer, scheduling, assignment or analytics yet.

### 6.8 Telephony inbound and outbound

**Inbound:**

1. Twilio posts `To`, `From`, `CallSid` to `/telephony/twilio/voice`.
2. Optional signature validation.
3. Resolve the DID globally; reject unknown/inactive.
4. Reuse an existing active session for the same `CallSid` (webhook retries).
5. Resolve agent; full pool → busy callback.
6. `prepare_inbound_telephony_call`: caller ANI → retailer match or provisional retailer; DNC; admission.
7. Return TwiML `<Connect><Stream>` with a signed media token.
8. Media WebSocket converts μ-law ↔ PCM16 and runs the same `VoiceSessionRunner`.

**Outbound (operator-initiated):**

- Requires consent, allowlist/test mode, quiet hours and an outbound-capable DID.
- `place_call()` posts to Twilio Calls API with status callbacks.
- Busy/no-answer reopens the callback with a due time; attempts are recorded.
- No unattended campaign dialer.

### 6.9 Data model

**Identity and audit (8 tables):** `organizations`, `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `refresh_tokens`, `audit_events`.

**Sales (25 tables):**

| Group | Tables |
|---|---|
| Import provenance | `import_batches`, `import_rows` |
| Network | `distributors`, `retailers`, `retailer_contacts`, `retailer_preferences` |
| Catalogue | `brands`, `products`, `product_packs` |
| History and stock | `purchase_history`, `inventory_snapshots`, `distributor_inventory` |
| Compliance | `suppression_entries`, `call_consents` |
| Calls | `call_scenarios`, `call_sessions`, `outbound_attempts` |
| Orders | `orders`, `order_items` |
| Follow-up | `callbacks`, `complaints` |
| Campaigns | `campaigns`, `campaign_members` |
| Routing | `agents`, `telephony_numbers` |

**Platform (3 tables):** `idempotency_keys`, `outbox_events`, `notifications`.

Key constraints:

- orders: unique `(organization_id, order_number)`;
- order items: unique `(order_id, product_pack_id)`, `quantity_packs >= 1`;
- call sessions: unique `provider_call_sid`, index `(organization_id, retailer_id, started_at)`;
- telephony numbers: unique `(provider, phone_e164)` globally;
- idempotency: unique `(organization_id, scope, idempotency_key)`;
- callbacks: indexes on `(organization_id, status, created_at)` and `(organization_id, status, due_at)`;
- campaigns: unique `(campaign_id, retailer_id)`.

`transcript` and `metrics` are JSONB on `call_sessions`.

### 6.10 API surface

| Group | Endpoints | Examples |
|---|---|---|
| Auth | 4 | `POST /auth/login`, `/refresh`, `/logout`, `GET /me` |
| Sales | 30 | retailers, products, dashboard, orders, callbacks, campaigns, notifications, inbound resolve, DNC |
| Voice | 3 + WS | `POST /voice/sessions`, `/ticket`, `GET /sessions/{id}`, `WS /stream` |
| Telephony | 11 | numbers, agents, readiness, outbound, Twilio voice/status/stream |
| Admin | 4 | users, outbox events |
| Audit | 1 | `GET /audit/events` |
| Health | 2 | `/health/live`, `/health/ready` |
| Metrics | 1 | `/metrics` |

The OpenAPI document is exported to `contracts/openapi.json` and drives the frontend types.

### 6.11 Frontend internals

| File | Responsibility |
|---|---|
| `app/page.tsx` | Live sales console |
| `app/admin/page.tsx` | Operations shell |
| `features/sales/live-console.tsx` | Retailer selection, mic capture, WebSocket, audio playback, transcript, order panel, metrics |
| `features/admin/admin-console.tsx` | Queue, campaigns, telephony, retailers, inbound, callbacks, orders, playbooks, compliance, data quality, audit |
| `features/foundation/health-check.tsx` | Runtime mode and readiness display |
| `lib/api/client.ts` | Typed API client |
| `lib/api/generated/schema.d.ts` | Generated OpenAPI types |

The live console’s `MicCapture` class handles echo cancellation, 16 kHz resampling, 100 ms frames and client barge detection. Playback uses `AudioContext` for streaming PCM and an `Audio` queue for REST WAV fallback.

---

## 7. Security, tenancy and compliance

| Control | Implementation |
|---|---|
| Password hashing | Argon2id, 12-character minimum |
| Access token | JWT, 15-minute default, issuer/audience/expiry/jti |
| Refresh token | Opaque, SHA-256 hashed at rest, 7-day default, rotating, revocable |
| RBAC | Permission codes; roles map to permissions; endpoints require permissions |
| Tenant scope | Server-derived `organization_id`; client-supplied org IDs rejected |
| WebSocket auth | Short-lived single-session ticket (60 s) instead of the access token in the query string |
| Provider secrets | Server-side only; never sent to the browser |
| Webhook security | Optional Twilio signature validation; signed media token |
| Audit | Append-only `audit_events` with actor, action, entity, before/after, request ID |
| Rate limiting | Fixed window on login/API/webhook; Redis with in-memory fallback |
| Synthetic data | `SYNTHETIC_DATASET_LOCK=true`; live calls disabled by default |
| Recording | Disabled by default; requires explicit policy approval |
| DNC | Pre-call and in-session suppression; audited removal |

Not implemented: SSO, KMS/secrets manager, mandatory webhook signatures, PII retention/deletion jobs, recording consent policy, security testing/pentest.

---

## 8. Observability and failure handling

### 8.1 Observability

- Structured JSON logs via `structlog`, with request and correlation IDs.
- `RequestContextMiddleware` adds `X-Request-ID` and `X-Process-Time-Ms`.
- Prometheus `/metrics`: HTTP requests and latency, tool calls by tool/outcome, provider errors by stage.
- Per-turn STT/LLM/TTS/first-audio metrics persisted in `call_sessions.metrics` and streamed to the UI.
- Audit events for orders, confirmation, suppression, callbacks, complaints and admin changes.

Missing: distributed traces, p95/p99 SLOs, provider error budgets, queue-wait dashboards, cost dashboards.

### 8.2 Failure behaviour

| Failure | Behaviour |
|---|---|
| Missing/invalid Sarvam key | `503 voice_provider_not_configured` |
| STT empty | Turn ignored; state returns to listening |
| Chat provider error | Honest error; callback/escalation path |
| Streaming TTS failure | REST WAV fallback |
| TTS error | Error event; no fabricated audio |
| Browser mic denied | Typed input uses the same pipeline |
| DNC retailer | `409 retailer_suppressed`; suppression fails closed |
| Duplicate webhook | Existing session reused by `CallSid` |
| Capacity reached | `429`; busy callback for telephony |
| Worker crash mid-outbox | Stale `processing` row reclaimed |
| Duplicate confirmation | Same confirmed order returned; no second event |
| Invalid/expired ticket | WebSocket closes 4401/4409 |

---

## 9. Implementation map

| Concern | File(s) |
|---|---|
| App factory, middleware, lifespan | `backend/app/main.py` |
| Settings and safety defaults | `backend/app/core/config.py` |
| Database engine/session | `backend/app/core/db.py` |
| Redis client | `backend/app/core/redis.py` |
| Rate limiting | `backend/app/core/rate_limit.py` |
| Metrics | `backend/app/core/metrics.py` |
| Request context/logging | `backend/app/core/middleware.py`, `logging.py` |
| Readiness | `backend/app/core/readiness.py` |
| Auth/RBAC/tenant deps | `backend/app/api/deps.py`, `modules/identity/*` |
| Sales domain | `backend/app/modules/sales/service.py`, `models.py`, `schemas.py` |
| Voice orchestration | `backend/app/modules/voice/agent.py`, `runner.py`, `tools.py` |
| Sarvam client / streaming TTS | `backend/app/modules/voice/client.py`, `streaming.py` |
| Realtime ticket | `backend/app/modules/voice/tickets.py` |
| Telephony bridge | `backend/app/modules/telephony/media.py`, `outbound.py`, `security.py` |
| Outbox / idempotency / notifications | `backend/app/modules/platform/*` |
| Background worker | `backend/app/worker.py` |
| Migration history | `backend/alembic/versions/*` |
| Seed and import | `backend/scripts/seed_admin.py`, `import_workbook.py` |
| Evals and smoke | `backend/scripts/run_llm_evals.py`, `telephony_smoke.py`, `inbound_concurrency.py` |
| Frontend console | `frontend/src/features/sales/live-console.tsx` |
| Admin console | `frontend/src/features/admin/admin-console.tsx` |
| Typed API client | `frontend/src/lib/api/client.ts`, `generated/schema.d.ts` |
| Local dependencies | `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile` |

---

## 10. Runbook

### 10.1 Start

```powershell
docker compose up -d

cd backend
.venv\Scripts\python.exe -m alembic upgrade head
$env:SEED_ADMIN_PASSWORD="MaricoDemo!2026"
.venv\Scripts\python.exe scripts\seed_admin.py
.venv\Scripts\python.exe scripts\import_workbook.py
$env:VOICE_ADAPTER="sarvam"
$env:LLM_ADAPTER="sarvam"
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Second terminal:

```powershell
cd frontend
npm run dev
```

Open `http://localhost:3000`, sign in with the demo admin, select R002, start the voice call.

### 10.2 Verify

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health/ready
Invoke-WebRequest http://localhost:3000
```

### 10.3 Test

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check app tests scripts alembic
.venv\Scripts\python.exe -m mypy app
```

### 10.4 Worker mode

```powershell
$env:BACKGROUND_JOBS_IN_API="false"
.venv\Scripts\python.exe -m app.worker
```

---

## 11. Implemented versus not implemented

| Capability | State |
|---|---|
| Browser voice loop (STT, LLM, streaming TTS, barge-in, typed fallback) | Implemented and tested |
| Identity gate and purchase-history personalisation | Implemented and tested |
| 11 language voices; 4 live-exercised | Implemented; 7 configured not verified |
| Pack-level order capture and snapshot stock validation | Implemented and tested |
| Hash-bound confirmation and replay safety | Implemented and tested |
| Immutable order revision ledger / transcript-turn FK | **Not implemented** (ADR design) |
| Audit, outbox, notifications | Implemented and tested |
| Idempotency primitive | Implemented; wired to admin user creation |
| Atomic admission, one active call per retailer, agent routing | Implemented (single database) |
| Callbacks, complaints, DNC | Implemented and tested |
| Campaign queue | Implemented (browser dialer) |
| Twilio inbound media bridge | Implemented; local smoke, no live DID |
| Twilio outbound Calls API | Implemented; consent/allowlist/quiet hours, not live-tested |
| Streaming STT | **Not implemented** (REST STT) |
| OMS submission/acknowledgement | **Blocked** (no contract) |
| GST calculation | **Blocked** (policy) |
| Live inventory/reservation | **Blocked** (source/SLA) |
| Distributor legal names | **Blocked** (authoritative registry) |
| Multi-region / multi-AZ / provider failover | **Proposed** |
| SIP warm transfer | **Not implemented** |
| External notifications (WhatsApp/Slack/email) | **Not implemented** |
| 100-call carrier load test | **Not run** |

---

## 12. Presentation talking points

1. **The product is a seller, not an IVR.** It runs the full loop to a structured, confirmed order.
2. **The hard problem is truth, not conversation.** Price, pack, stock, totals, confirmation and DNC are deterministic backend decisions.
3. **The LLM is a tool selector.** A custom loop, typed tools, max 8 iterations, no database access.
4. **Three paths, one core.** Browser REST/WS, Twilio media, and operator REST all use the same domain rules.
5. **Strong order consistency.** One transaction for order/items/audit/outbox; hash-bound confirmation; stale read-back rejected.
6. **Replay-safe by design.** Outbox with `SKIP LOCKED`, bounded retries, idempotency keys, webhook dedupe by `CallSid`.
7. **Concurrency is guarded, not claimed.** Atomic admission, one active call per retailer, least-loaded agent routing, per-agent ceilings; no load test yet.
8. **Barge-in is real.** Speech stops TTS, flushes playback and answers only the new turn.
9. **Docker buys reproducibility, not production HA.** Postgres 16 and Redis 7 with pinned versions and volumes; the app runs on the host in development.
10. **Honest boundaries.** Browser voice, dated snapshot, unresolved GST, no live OMS, no PSTN claim.

### 12.1 Demo path

1. Sign in; select R002 Modern Kirana Store.
2. Start voice call; answer language, confirm identity.
3. Ask for Parachute 500 ml × 12; show snapshot stock and draft line.
4. Interrupt during the read-back; show audio stops and the agent answers the change.
5. Confirm; show order status, audit and notification.
6. Show DNC retailer R001 blocked at session start.
7. If asked, run `telephony_smoke.py` to show the inbound media bridge without a carrier.

### 12.2 Likely questions

| Question | Answer |
|---|---|
| Is this a real phone call? | Browser voice today. Twilio inbound/outbound adapters exist and were locally smoke-tested; no live DID/carrier call. |
| Why a monolith? | One transaction for order truth; voice runner and worker are separate processes; extract services when load demands. |
| How do you stop hallucination? | The model cannot set price/stock/confirmation; tools validate; stale hash rejected; audit. |
| Is the order revisioned? | Hash-bound confirmation is implemented; immutable revisions are design (ADR 0003). |
| How does load balancing work? | Least-loaded active agent, per-agent ceiling, atomic org admission; database-backed, not an external L7. |
| What happens on interruption? | Cancel TTS, `stop_audio`, flush playback, next turn only. |
| Is stock live? | No — 2026-11-20 snapshot, labelled, validated; no reservation code. |
| What is missing? | Live carrier, consent policy, streaming STT, OMS contract, GST, inventory, revision ledger, SIP, multi-region, load test. |

---

## Appendix A — Environment variables that matter

| Variable | Purpose | Default |
|---|---|---|
| `DATABASE_URL` | Async PostgreSQL DSN | `postgresql+asyncpg://marico:marico@127.0.0.1:5432/marico` |
| `REDIS_URL` | Redis DSN | `redis://127.0.0.1:6379/0` |
| `SECRET_KEY` | JWT signing key | dev placeholder — replace |
| `ACCESS_TOKEN_TTL_MINUTES` | Access token lifetime | 15 |
| `REFRESH_TOKEN_TTL_DAYS` | Refresh token lifetime | 7 |
| `SARVAM_API_KEY` | Sarvam key | unset |
| `VOICE_ADAPTER` / `LLM_ADAPTER` | `mock` or `sarvam` | `mock` |
| `VOICE_MAX_CONCURRENT_CALLS` | Organisation admission cap | 100 |
| `VOICE_STREAMING_TTS` | Use Bulbul WebSocket | true |
| `VOICE_STT_AUTO_LANGUAGE` | Saaras auto-detect | true |
| `BACKGROUND_JOBS_IN_API` | Run outbox/callbacks in API | true |
| `OUTBOX_MAX_ATTEMPTS` | Retry ceiling | 5 |
| `ALLOW_REAL_CALLS` | Live outbound safety | false |
| `SYNTHETIC_DATASET_LOCK` | Block synthetic live dialing | true |
| `CALL_RECORDING_ENABLED` | Recording | false |
| `TWILIO_VALIDATE_SIGNATURE` | Webhook signature check | false (must be true in production) |

## Appendix B — Glossary

| Term | Meaning |
|---|---|
| **Turn** | One retailer utterance and the agent's response. |
| **Runner** | `VoiceSessionRunner`, one per active call. |
| **Tool** | Typed function the LLM may request; backend executes it. |
| **Brief** | Deterministic retailer context preloaded after identity. |
| **Snapshot** | Dated distributor stock; never live availability. |
| **Outbox** | Table written with a business mutation; worker delivers side effects. |
| **Admission** | Atomic capacity decision before creating a call session. |
| **Barge-in** | Retailer speech interrupting agent audio. |
| **Hash-bound confirmation** | Confirmation tied to a canonical summary hash. |
