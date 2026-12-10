# Architecture Overview

- **Status:** Phase 2 platform + Phase 3 data foundation + live browser voice prototype
- **Related decisions:** `docs/decisions/decision-log.md`
- **Voice:** `docs/architecture/voice-architecture.md`
- **Last updated:** 2026-12-09

## 1. Purpose

MARICO is a web-based General Trade sales and telecalling platform. This repository now demonstrates the full synthetic workflow: workbook ingestion, retailer context, catalogue and distributor snapshot stock, a live browser voice conversation with Sarvam STT/LLM/TTS, deterministic order tools and explicit confirmation.

The prototype is a browser audio session, not a PSTN telephone call. Telephony and recording remain disabled. All retailer data is synthetic.

This document describes the intended production shape and the implemented prototype. Where they differ, the implementation report and voice architecture document are authoritative.

## 2. Architecture style

The system starts as a **modular monolith**:

- One backend codebase with explicit domain modules.
- One PostgreSQL database as the system of record.
- Redis for queues, locks, realtime tickets and ephemeral coordination.
- Independently deployable processes for the API, background workers and realtime voice gateway.
- Provider-specific code isolated behind adapters.

We are deliberately not starting with microservices. The transactional rules around orders, confirmations, inventory and audit are easier to keep correct in one database and one codebase. Processes can be split later along existing module boundaries.

```text
Browser
  │  HTTPS / WebSocket
  ▼
Next.js web application
  │  typed REST client + realtime ticket
  ▼
FastAPI API
  ├── identity / RBAC
  ├── retailers / catalog / inventory
  ├── suppression / campaigns
  ├── calls / voice / AI tools
  ├── orders / OMS boundary
  ├── callbacks / complaints
  └── audit / AI evaluation
        │
        ├── PostgreSQL (system of record)
        ├── Redis (queues, locks, tickets)
        ├── Celery workers (async work)
        └── Realtime voice gateway (separate process)

External boundaries, all behind adapters:
  TelephonyAdapter · VoiceAdapter · LLMAdapter · OMSAdapter · StorageAdapter
```

## 3. Deployable units

| Unit | Entrypoint | Responsibility |
|---|---|---|
| Web | `frontend` | Operator UI, typed API client, live call console |
| API | `backend/app/main.py` | REST API, RBAC, validation, audit, webhooks |
| Worker | `backend/app/worker.py` | Campaign dispatch, ingestion, outbox, OMS retries, SLA timers |
| Realtime gateway | `backend/app/realtime_main.py` | Media bridge, voice session lifecycle, low-latency events |
| PostgreSQL | Container or managed service | Durable system of record |
| Redis | Container or managed service | Broker, locks, ephemeral state |

The realtime gateway and workers use the same domain services and database as the API. They are separate processes for scaling and failure isolation, not separate services with duplicated business rules.

## 4. Backend module boundaries

Each module owns its models, schemas, repository, service and domain events. Cross-module writes go through service interfaces, not direct table manipulation by another module.

| Module | Owns |
|---|---|
| `identity` | organisations, users, roles, permissions, sessions |
| `retailers` | retailers, contacts, addresses, territories, preferences, purchase history |
| `catalog` | brands, categories, products, pack definitions |
| `inventory` | distributors, inventory snapshots, current inventory, soft reservations |
| `suppression` | DNC and suppression entries, pre-call suppression checks |
| `campaigns` | campaigns, audiences, approvals, runs, call attempts |
| `calls` | call events, dispositions, callbacks, complaints |
| `orders` | order revisions, items, confirmations, submissions, acknowledgements |
| `queues` | callback, complaint and escalation work queues |
| `audit` | append-only audit events and audit queries |
| `platform` | idempotency keys, transactional outbox, retry metadata |
| `ai_eval` | AI sessions, turns, tool invocations, prompt versions, evaluations |
| `ingestion` | workbook imports, raw staging, validation, reconciliation reports |

The initial database uses one PostgreSQL schema with module-prefixed table names. Module boundaries are enforced in code first. Schema-per-module can be revisited if the boundary needs stronger database-level enforcement.

## 5. Provider adapters

Adapters translate between provider-specific payloads and internal typed contracts. They do not contain business rules.

### TelephonyAdapter

Responsibilities:

- Initiate, cancel, transfer and hang up calls.
- Normalise call statuses and webhook events.
- Normalise media-stream framing and audio format.
- Verify provider webhook signatures.

Constraints:

- No provider selected in Phase 1.
- The default adapter is `mock`.
- Synthetic dataset numbers are blocked by a separate safety guard before any adapter is invoked.
- A live adapter cannot be enabled by configuration alone; it requires a reviewed compliance checklist and an explicit production mode.

### VoiceAdapter

Responsibilities:

- Open and close a voice session.
- Accept inbound audio and emit outbound audio.
- Report transcripts, partial transcripts and tool-call requests.
- Support cascaded STT → LLM → TTS and realtime speech-to-speech.

Constraints:

- Mock/cascaded implementation is the first working path.
- The architecture must preserve barge-in, VAD, DTMF and low-latency event handling.
- Browser audio simulation is a development tool, not a production telephone call.

### LLMAdapter

Responsibilities:

- Chat completion and structured tool calls.
- Model selection through environment configuration.
- Prompt and tool-schema versioning.

Constraints:

- The LLM never writes directly to the database.
- Tools call domain services with the same validation as the API.
- The LLM cannot set prices, bypass inventory checks or create a confirmed order.
- Order confirmation is validated deterministically by the domain layer.

### OMSAdapter

Responsibilities:

- Submit a confirmed order revision.
- Report submission failure, pending acknowledgement and acknowledgement.
- Support idempotent retries.

Constraints:

- The first implementation is simulated and visibly labelled.
- Retailer confirmation and OMS acknowledgement are separate events.
- The UI and API must never imply a live Marico connection.

### StorageAdapter

Responsibilities:

- Store and retrieve recordings and transcripts when recording is enabled.
- Issue short-lived access URLs.

Recording is disabled by default.

## 6. Core data flow

### Call flow

```text
Campaign approved
  → audience snapshot
  → worker selects eligible retailer
  → pre-call eligibility check
  → suppression recheck immediately before dial
  → TelephonyAdapter.dial
  → realtime session established
  → VoiceAdapter / LLM tools
  → transcript + events persisted
  → disposition / callback / complaint / order draft
  → wrap-up
```

Eligibility is not evaluated only when the audience is built. It is rechecked immediately before every dial attempt, and the check result is persisted with the attempt.

### Order flow

```text
Retailer intent
  → resolve product and pack
  → clarify ambiguity
  → validate quantity against mapped distributor snapshot
  → calculate with distributor billing price
  → create immutable order revision
  → read back complete summary
  → explicit retailer confirmation
  → submit confirmed revision to OMS adapter
  → OMS acknowledgement (separate event)
```

Any change after confirmation creates a new revision and invalidates the previous confirmation. A soft reservation may be held with a TTL, but it is not a real distributor stock hold.

## 7. Safety invariants

These invariants are non-negotiable:

1. Never dial a synthetic dataset phone number through a live telephony provider.
2. Never run a campaign without manager approval.
3. Recheck suppression immediately before every call attempt.
4. Ask about current shelf stock; never present purchase history as shelf stock.
5. Use distributor billing price for order calculations; MRP is reference only.
6. Never invent discounts, pack conversions, availability or retailer preferences.
7. Validate quantities against the mapped distributor's snapshot.
8. Require explicit confirmation of the latest complete order summary.
9. Invalidate confirmation after any order change.
10. Keep retailer confirmation and OMS acknowledgement separate.
11. Audit and idempotency are required for critical actions.
12. No dashboard metric may be fabricated or presented as live if it is simulated.

## 8. Security and tenancy

- All relevant entities carry `organization_id`.
- The backend enforces tenant scoping; the frontend is not a security boundary.
- RBAC is permission-based, with the initial roles `Admin`, `Sales Manager`, `Sales Operator` and `Distributor`.
- Critical mutation endpoints require an `Idempotency-Key`.
- Audit events are append-only.
- PII is minimised in logs and model prompts.
- Recording is disabled until policy and legal approval.

## 9. Implemented scope (prototype)

Implemented:

- Repository structure and documentation.
- Python/FastAPI application shell and typed settings.
- Health checks, request correlation and structured logging.
- Next.js/Tailwind operator console.
- PostgreSQL and Redis via Docker Compose.
- Phase 2 identity, RBAC, audit, idempotency and transactional outbox.
- Phase 3 workbook ingestion with raw provenance and normalized data.
- Retailer context, catalogue, pack, purchase-history, snapshot inventory and suppression APIs.
- Draft order, stock validation, explicit confirmation, audit and `order.confirmed` outbox event.
- Live browser voice: Sarvam Saaras STT → Sarvam-105B tools → Bulbul TTS over WebSocket.
- Barge-in, typed fallback, transcript, tool activity, order panel and per-turn latency metrics.
- Callback, complaint, DNC and escalation tools.

Not implemented or not claimed:

- PSTN telephony, number provisioning and India KYC.
- Call recording and recording retention policy.
- Live distributor inventory integration.
- GST rates and tax-inclusive/exclusive pricing.
- Shelf-stock observation persistence.
- Production OMS acknowledgement.
- Campaign scheduling, approvals and audience execution at scale.
- Production streaming STT/TTS (the current path uses REST STT/TTS).
- A demonstrably sub-second response time.

## 10. Related documents

- `docs/decisions/decision-log.md`
- `docs/architecture/call-lifecycle.md`
- `docs/architecture/order-lifecycle.md`
- `docs/architecture/security-and-audit.md`
- `docs/architecture/phase-3-domain-model.md`
- `docs/architecture/phase-3-erd.md`
- `docs/architecture/phase-3-import-design.md`
- `docs/architecture/voice-architecture.md`
- `docs/architecture/requirements-traceability.md`
- `docs/reports/phase-3-implementation.md`
- `docs/presentation/marico-demo.md`
- `docs/data/source-profile.md`
- `docs/data/discrepancies.md`
- `docs/reports/phase-1.md`
- `docs/reports/phase-2.md`
