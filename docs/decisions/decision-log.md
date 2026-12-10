# MARICO Decision Log

- **Status:** Active
- **Last updated:** 2026-12-09
- **Owner:** Lead full-stack engineer
- **Scope:** Architecture and product decisions for the MARICO Intelligent Sales OS

This log is the source of truth for approved decisions, assumptions, external dependencies and unresolved items. Implementation must not silently contradict an approved decision. A future change requires a new entry and an updated status.

## Status vocabulary

| Status | Meaning |
|---|---|
| `Approved` | Decision is accepted and implementation may rely on it. |
| `Provisional` | Decision is accepted for the prototype and must be revisited before production. |
| `Unresolved` | Decision is not made; implementation must not assume an answer. |
| `Superseded` | Replaced by a later decision. |

---

## Approved decisions

### D-001 — Dataset location, inspection and reconciliation

- **Decision:** The canonical workbook is `data/raw/Marico_Synthetic_Data.xlsx`. Inspect the actual workbook before designing ingestion. Record sheet names, columns, data types, nulls, duplicates and relationships. Expected records supplied by the business are:
  - `Retailer_Master`: 100
  - `Product_Master`: 20
  - `Purchase_History`: 1,000
  - `Distributor_Inventory`: 200
  - `Retailer_Preferences`: 100
  - `Call_Scenarios`: 19
- **Rationale:** The workbook is the authoritative source for the prototype. Expected counts are a reconciliation target, not permission to modify or discard source records.
- **Status:** `Approved`
- **Unresolved dependency:** The workbook was not present in the repository at the start of Phase 1. Actual inspection and count reconciliation remain pending.

### D-002 — Provider-independent telephony boundary

- **Decision:** Use a `TelephonyAdapter` interface. Keep call initiation, call status, webhooks and media-streaming logic inside provider-specific adapters. Do not select or integrate a live telephony provider until Indian calling, consent, compliance and technical requirements have been reviewed.
- **Rationale:** Avoid provider lock-in and prevent accidental non-compliant dialing.
- **Status:** `Approved`
- **Unresolved dependency:** Provider selection and India compliance review (TRAI/DLT, consent, recording, number policy).

### D-003 — Voice architecture

- **Decision:** Define a common `VoiceAdapter` interface supporting both cascaded STT → LLM → TTS and realtime speech-to-speech. Start development and automated testing with a mock/cascaded implementation. Preserve the architecture for a realtime provider later.
- **Rationale:** The prototype must be testable without a live voice provider, while not blocking a low-latency production path.
- **Status:** `Approved`
- **Unresolved dependency:** Live voice provider selection and realtime transport details.
- **Guardrail:** A browser voice simulation must never be described as a production telephone call.

### D-004 — Language configuration

- **Decision:** Language is configurable per retailer and per campaign. Prioritise English (`en-IN`) and Hindi (`hi-IN`) for the first working voice integration. Preserve support for every language represented in the dataset.
- **Rationale:** The retailer base is multilingual and language affects confirmation accuracy.
- **Status:** `Approved`
- **Unresolved dependency:** Actual language distribution requires workbook inspection.
- **Evaluation requirement:** Add language-specific tests for code-switching, numbers, quantities, product names and order confirmation.

### D-005 — Provider-independent LLM boundary

- **Decision:** Use a provider-independent `LLMAdapter` with environment-based configuration. Keep prompts, tool schemas and business logic separate. Apply PII minimisation and prevent customer data from being used for model training where provider controls allow.
- **Rationale:** Avoid vendor lock-in and protect retailer data.
- **Status:** `Approved`
- **Hard rule:** The LLM must never independently set prices, bypass inventory checks or create confirmed orders.
- **Unresolved dependency:** LLM provider, model, data residency and contractual controls.

### D-006 — Simulated OMS first

- **Decision:** Implement a simulated OMS adapter first. Clearly distinguish simulated submission, submission failure, pending acknowledgement and acknowledgement. Keep a production OMS adapter boundary for future integration.
- **Rationale:** The prototype needs a complete order lifecycle without falsely claiming ERP connectivity.
- **Status:** `Approved`
- **Hard rule:** Never imply that the simulated OMS is a live Marico system.

### D-007 — Snapshot validation and soft reservations

- **Decision:** Validate requested quantities against a distributor inventory snapshot. Implement an application-level soft reservation ledger with TTL, atomic quantity validation, idempotency, expiry, release and reconciliation. Label it as a prototype reservation, not a real distributor stock hold.
- **Rationale:** Prevent overselling inside the prototype without pretending to reserve real distributor inventory.
- **Status:** `Approved`
- **Unresolved dependency:** A future distributor integration contract is required for real reservations.

### D-008 — Retailer-to-distributor mapping

- **Decision:** Use the workbook mapping wherever valid. Provide a manager workflow for missing or invalid assignments. Resolve stock and billing price using the mapped distributor.
- **Rationale:** Inventory and price are distributor-specific.
- **Status:** `Approved`
- **Unresolved dependency:** Mapping completeness and validity require workbook inspection.

### D-009 — Pricing and tax

- **Decision:** Use `Distributor_Billing_Price_INR` for illustrative order calculations. MRP is reference information only. Do not invent discounts, schemes or promotional prices. Keep tax treatment configurable and mark GST inclusion/exclusion as unresolved pending business confirmation.
- **Rationale:** The prototype must not create commercial facts that are not in the source data.
- **Status:** `Approved` for billing-price usage; `Unresolved` for GST treatment.
- **Unresolved dependency:** Business confirmation of GST-inclusive vs GST-exclusive pricing and any tax display rules.

### D-010 — Multi-tenancy

- **Decision:** Include `organization_id` in relevant database entities from the beginning. Operate initially with one organisation. Enforce tenant scoping server-side. SSO is deferred.
- **Rationale:** Tenant scoping is expensive to retrofit; a single-organisation launch does not justify a separate architecture.
- **Status:** `Approved`
- **Unresolved dependency:** SSO provider and enterprise identity requirements.

### D-011 — Shelf stock vs purchase history

- **Decision:** Ask the retailer about current stock. Store reported quantity, reported unit, observation timestamp and call evidence. Purchase history may inform suggestions but must never be represented as actual shelf stock. Do not infer box-to-piece conversions without a configured conversion.
- **Rationale:** Purchase history is not physical shelf inventory.
- **Status:** `Approved`
- **Data consequence:** Shelf-stock observations are a separate entity from purchase history and distributor inventory.

### D-012 — Order confirmation

- **Decision:** Require explicit retailer confirmation of the latest complete order summary. Store the confirmation transcript turn, order summary hash and timestamp. Any modification invalidates the previous confirmation. Use deterministic state validation and a DTMF fallback where supported. Keep retailer confirmation separate from distributor/OMS acknowledgement.
- **Rationale:** A confirmed order must be evidence-backed and reproducible.
- **Status:** `Approved`
- **Implementation consequence:** Orders are revisioned; confirmations bind to a revision and summary hash.

### D-013 — Callback and complaint handling

- **Decision:** Implement configurable SLA settings. Use sensible prototype defaults clearly labelled as defaults, not official Marico SLAs. Persist callback, complaint and escalation records.
- **Rationale:** Operational follow-up must be visible and measurable without inventing contractual commitments.
- **Status:** `Approved`
- **Unresolved dependency:** Official SLA values and escalation ownership.

### D-014 — Deployment and retention

- **Decision:** Keep deployment region configurable, with an India region preferred where available. Recording is disabled by default until the required policy and legal approval is available. Implement configurable retention settings and audit logging.
- **Rationale:** Privacy, legal and data-residency requirements must be explicit.
- **Status:** `Approved`
- **Unresolved dependency:** Final hosting region, recording policy and retention schedule.

### D-015 — Modular monolith with independent workers and realtime process

- **Decision:** Start with a modular monolith. Deploy background workers and the realtime voice gateway as independent processes from the same codebase where appropriate. Avoid premature microservices.
- **Rationale:** Preserve strong transactional boundaries and a single deployment model while allowing workload-specific scaling.
- **Status:** `Approved`

### D-016 — Phase 1 safety defaults

- **Decision:** Phase 1 ships with mock adapters, `ALLOW_REAL_CALLS=false`, `SYNTHETIC_DATASET_LOCK=true`, recording disabled and no live provider credentials. Health endpoints report dependency readiness only; they do not claim external integrations are live.
- **Rationale:** The foundation must be safe by default and honest about what is connected.
- **Status:** `Approved`

### D-017 — Windows/Docker IPv4 loopback and bounded connection timeouts

- **Decision:** Local PostgreSQL, Redis and API defaults use `127.0.0.1` rather than `localhost`. Database and Redis clients use bounded connection timeouts. Templates and documentation use the same IPv4 loopback addresses.
- **Rationale:** On this Windows/Docker Desktop setup, `localhost` resolves to IPv6 first and the IPv6 proxy path accepts TCP but stalls for PostgreSQL and Redis application traffic. `127.0.0.1` works immediately. Bounded timeouts surface failures without a 60-second readiness hang.
- **Status:** `Approved`
- **Note:** This is an environment-compatible default, not a claim that IPv6 is unsupported everywhere.

### D-018 — Local authentication and token model

- **Decision:** Phase 2 uses Argon2id password hashing, short-lived JWT access tokens with issuer/audience validation, and opaque database-backed refresh tokens that are hashed at rest and rotated on refresh. Logout revokes the refresh token. The authentication service is provider-independent so SSO can replace it later.
- **Rationale:** A secure local authentication baseline is required before SSO is reviewed. Opaque refresh tokens can be revoked; short-lived access tokens limit exposure.
- **Status:** `Approved`
- **Unresolved:** SSO provider and enterprise identity remain deferred (U-011).

### D-019 — Permission-based RBAC and tenant scoping

- **Decision:** Roles are `Admin`, `Sales Manager`, `Sales Operator` and `Distributor`. Endpoints require explicit permission codes. All organisation-owned records carry `organization_id`, and every service query is scoped from the server-authenticated principal. Client-supplied organisation IDs are rejected by request schemas.
- **Rationale:** Hiding actions in the frontend is not security. Tenant scoping must be enforced server-side from the first persisted models.
- **Status:** `Approved`

### D-020 — Database-backed idempotency and transactional outbox

- **Decision:** Idempotency keys are organisation- and operation-scoped, stored with a request fingerprint and replayable response. Reuse with the same payload replays the response; reuse with a different payload conflicts; an in-progress key is rejected. Business mutations enqueue outbox events in the same database transaction. Outbox workers claim events with `FOR UPDATE SKIP LOCKED`, increment attempts, retry with bounded backoff, mark failures and reclaim stale processing.
- **Rationale:** Critical business actions and external-event handling must be safe under retries and concurrency.
- **Status:** `Approved`

### D-021 — Phase 2 schema baseline

- **Decision:** The Phase 2 baseline is a single PostgreSQL schema with module-owned tables and a linear Alembic migration (`b9ba1491c6eb`). Tenant-owned tables include `organization_id`; permissions are global reference data.
- **Rationale:** A single schema keeps transactional integrity simple for the modular monolith while preserving module ownership in code.
- **Status:** `Approved`

### D-022 — Phase 3 data foundation and provenance

- **Decision:** Implement the Phase 3 data foundation as a lean, organization-scoped schema: import batches and raw staged rows, distributors, retailers/contacts/preferences, brands/products/packs, purchase history, immutable inventory snapshots and lines, suppression entries, call scenarios, call sessions, orders, order lines, callbacks and complaints. The workbook is read-only. The importer records its SHA-256, size, import version, every raw row and a JSON reconciliation report, and normalizes in one transaction.
- **Rationale:** The prototype needs verified data and a confirmed order, not a full CRM. Raw evidence and provenance are preserved without overbuilding an issue-management surface.
- **Status:** `Approved`
- **Deviation:** `import_sheet_runs` and `import_issues` were folded into the batch report for the deadline. A queryable issue table remains a follow-up.

### D-023 — Distributor name gap is explicit, not invented

- **Decision:** When the source has no authoritative distributor name, store `distributors.name = NULL` with `name_status = 'pending_authoritative_source'` and show the gap in the UI. Do not derive a name from `D001`–`D010`.
- **Rationale:** The confirmed rule forbids invented names. A nullable field with an explicit status is safer than a placeholder that contaminates orders.
- **Status:** `Provisional`
- **Dependency:** Authoritative distributor registry before production order handoff.

### D-024 — Pack-count quantities and no conversion

- **Decision:** Quantity is the number of sellable packs. A 5-litre pack is quantity 1. No box/case/base-unit conversion is stored or inferred. Ambiguous product/pack requests return candidates and require clarification.
- **Rationale:** Confirmed business rule and the synthetic dataset’s mixed pack labels.
- **Status:** `Approved`

### D-025 — Inventory is an immutable dated snapshot

- **Decision:** Store inventory as immutable snapshot headers and lines. Workbook inventory is `source_kind='workbook_test'`, `data_classification='synthetic_test'`. Never present it as live availability. Stock validation uses the mapped distributor’s line in the latest snapshot.
- **Rationale:** The only source is a 2026-11-20 historical test snapshot.
- **Status:** `Approved`

### D-026 — Tax boundary with an unresolved status

- **Decision:** Do not store tax rates or calculate GST in Phase 3. Orders carry `tax_status='unresolved'` and no tax amount. The tax-calculation service boundary remains the Phase 7 integration point.
- **Rationale:** GST rates and inclusive/exclusive pricing are unresolved. Inventing a total would be a commercial fact not in the source.
- **Status:** `Approved` for the boundary; `Unresolved` for rates/basis.

### D-027 — DNC gate and audited removal

- **Decision:** Import `Do_Not_Call_Flag=Yes` as active retailer-level suppression. Reject a new voice session for a suppressed retailer. Removal is a separate endpoint requiring `suppression.remove`, a substantive reason, actor identity and a before/after audit event. Import never removes or reactivates a suppression.
- **Rationale:** Confirmed DNC rule; campaign/call execution must not bypass suppression.
- **Status:** `Approved`

### D-028 — Live browser voice via Sarvam, not PSTN

- **Decision:** The working demo uses a browser audio session: Sarvam Saaras STT, Sarvam-105B-conversations chat and Bulbul TTS over a persistent WebSocket. Telephony remains mock, `ALLOW_REAL_CALLS=false` and recording is disabled. The UI and API explicitly state that this is not a telephone call.
- **Rationale:** No telephony account/KYC exists; the brief permits a clearly identified browser fallback. This demonstrates the real conversation and order workflow without a compliance risk.
- **Status:** `Approved` for the prototype
- **Dependency:** Approved telephony account/KYC for PSTN.

### D-029 — Deterministic tools own business truth

- **Decision:** The LLM chooses tools but cannot set prices, bypass stock, convert packs, remove DNC or confirm an order without explicit confirmation text. Order state injected into the prompt is authoritative. Product/pack resolution, stock checks, totals and confirmation are backend functions.
- **Rationale:** Keeps business invariants outside the prompt and makes failures auditable.
- **Status:** `Approved`

### D-030 — Deterministic capture guards for order and confirmation

- **Decision:** When the retailer states a quantity and an order verb, force the first tool call to `set_order_item`, with pack size and pack count parsed from the retailer text. When the retailer confirms after a read-back, force `confirm_order` with the retailer’s words. Purchase-history SKUs are not accepted unless spoken.
- **Rationale:** LLM tool selection varies; silent missing lines or hallucinated read-backs are unacceptable for orders.
- **Status:** `Approved` for the prototype
- **Trade-off:** The guard is tuned for English/Hindi demo phrasing and needs a broader evaluation set.

### D-031 — Local demo credentials and latency honesty

- **Decision:** The local console pre-fills a synthetic demo account and scenario chips. The UI reports measured per-turn latency rather than claiming the <1 s target. The current REST TTS/STT path measures roughly 2.2–5.7 s end of speech to first audio.
- **Update 2026-12-10:** Bulbul streaming TTS is live; simple turns now measure 0.56–0.97 s end of speech to first audio. Confirmation and long read-backs remain 1.7–3.0 s.
- **Rationale:** The prototype must be usable in a live evaluation without hiding its current performance.
- **Status:** `Provisional`
- **Next:** Sarvam streaming STT; replace query-string JWT with a short-lived realtime ticket before deployment.

### D-032 — Verified retailer brief is preloaded, tools are dynamic

- **Decision:** After identity confirmation, compute a compact deterministic retailer brief (top SKUs, lapsed SKU, preferences, last order, recommendations, stock) and inject it into the system prompt. Remove `verify_identity` once verified and profile/history tools once the brief exists. Confirmation of identity is language-agnostic on the first retailer turn.
- **Rationale:** Removes 2–3 sequential tool/LLM rounds and makes the first discovery turn retailer-specific instead of generic. Measured identity turn: ~4.4 s before, ~0.7–1.3 s after.
- **Status:** `Approved` for the prototype
- **Trade-off:** The brief is a snapshot for the turn; exact stock and price still come from tools when the retailer asks.

### D-033 — Box/carton guard and concise response style

- **Decision:** A box, carton or case without an explicit pack count is never treated as packs. Tools are withheld for that turn and a server-side guard blocks `set_order_item`. Responses are capped at two short sentences / one question except order read-back, and a deterministic fallback prevents identity loops.
- **Rationale:** Confirmed quantity rule and conversation-quality requirement. “10 boxes” previously became 10 packs; it now asks for sellable packs.
- **Status:** `Approved` for the prototype
- **Trade-off:** Response style is prompt-enforced; the evaluation set should grow to cover more languages and phrasings.

### D-034 — Parallel TTS chunks and honest endpointing metrics

- **Decision:** Split spoken replies into ~45-character chunks and synthesise up to three concurrently, sending audio in order. Voice latency starts from the last speech frame and includes the VAD silence window; typed turns measure from pipeline start rather than queue arrival.
- **Rationale:** Reduces first-audio wait and removes misleading queue-wait inflation in the demo metrics.
- **Status:** `Approved` for the prototype
- **Next:** Sarvam streaming TTS WebSocket for sub-second first audio.

### D-035 — Inbound identity is ANI plus confirmed identity, never ANI alone

- **Decision:** Resolve an inbound caller by normalised phone number against organisation-scoped retailer contacts. A match loads the existing record. No match triggers identity capture (name, city, state) and a duplicate-name review; only then may a `provisional` retailer be created and the number linked. Speech never overwrites verified master data; an operator verifies the record in the admin console.
- **Rationale:** The number identifies a handset, not a person. A staff member, family member or a recycled number must not expose purchase history or create silent duplicates. Provisional records make uncertainty visible instead of polluting verified data.
- **Status:** `Approved` for the prototype
- **Trade-off:** The simulated admin resolver stands in for the telephony gateway until a DID exists. Production needs an OTP or registered-code step before disclosing order history.

### D-036 — Phone number strategy: virtual DID, not a personal mobile

- **Decision:** Use a provider-allocated virtual number (DID) for inbound AI calls. A personal number may be forwarded to that DID for a demo, and may be a verified outbound caller ID, but is not the production inbound identity.
- **Rationale:** A call to a personal mobile terminates on the handset; it cannot be streamed to the agent. A DID gives a stable business identity, call routing, provider records and the ability to move between carriers.
- **Status:** `Provisional`; provider and KYC pending
- **Next:** Exotel AgentStream or Plivo Audio Streams sandbox, number allocation and a public `wss://` gateway.

### D-037 — Barge-in, operator takeover and one active call per retailer

- **Decision:** Barge-in is server-authoritative: speech during playback cancels TTS, sends a `stop_audio` control, and the browser discards late chunks. An operator can pause the agent with `takeover`; the server ignores retailer turns until released. One retailer may have only one active call; a second attempt is rejected with `409 call_in_progress`, while different retailers may run concurrently.
- **Rationale:** Interrupting must stop the agent, not talk over it. A human takeover is a pause, not a second AI loop. Concurrent calls on one number are separate provider legs and must not share order context.
- **Status:** `Approved` for the prototype
- **Trade-off:** Takeover is not a SIP warm transfer. Admission uses a PostgreSQL advisory lock, which is atomic for one database but not a substitute for provider-level admission across regions.

### D-038 — Atomic organisation admission with a database advisory lock

- **Decision:** `create_call_session` acquires `pg_advisory_xact_lock` keyed by organisation before stale-session cleanup, capacity count and insert. The limit is `VOICE_MAX_CONCURRENT_CALLS`; exceeding it returns `429 call_capacity_reached`. A second active call for the same retailer still returns `409 call_in_progress`.
- **Rationale:** The previous count-then-insert could race and exceed the cap with two workers. The lock gives one atomic admission point without adding Redis to the prototype.
- **Status:** `Approved` for the prototype
- **Trade-off:** Database-local; a multi-region deployment needs a shared admission service. No load test yet.

### D-039 — Outbox consumer projects events into an in-app feed

- **Decision:** A background consumer claims pending outbox rows with `FOR UPDATE SKIP LOCKED`, projects each into an organisation-scoped `notifications` row exactly once, and marks the event processed. Failures retry with backoff. Orders, callbacks, complaints, DNC changes and user creation are enqueued. The dashboard shows the feed and unread count.
- **Rationale:** An outbox with no consumer is not delivery. The feed makes callbacks and confirmed orders visible without inventing an external channel.
- **Status:** `Approved` for the prototype
- **Trade-off:** In-app only; WhatsApp/Slack/email and escalation ownership remain open.

### D-040 — Streaming TTS with PCM playback

- **Decision:** Use the Sarvam Bulbul WebSocket with `linear16` at 16 kHz and play PCM through the browser `AudioContext`. Keep the REST WAV path as a fallback. Barge-in closes the TTS socket and clears scheduled buffers.
- **Rationale:** The REST path waited for complete chunks; streaming cut the first TTS chunk to 238–259 ms in the measured run.
- **Status:** `Approved` for the prototype
- **Trade-off:** STT is still REST; no server-side cancel exists in the TTS protocol, so barge-in closes and reopens the socket.

### D-041 — Inbound DID registry and Twilio media bridge

- **Decision:** A number is organisation-scoped data in `telephony_numbers`, linked to an agent name and language. The Twilio voice webhook resolves the number and caller ANI, opens a call session and returns a signed media-stream URL. The media adapter converts μ-law 8 kHz to PCM16 16 kHz and back, reusing the browser runner and tools.
- **Rationale:** The organisation can register an owned DID without a code change, and the same conversation/compliance logic serves browser and PSTN.
- **Status:** `Approved` for the prototype; no live DID configured
- **Trade-off:** The webhook needs a public HTTPS/WSS tunnel or deployment. Signature validation must be enabled with the auth token. Plivo/Exotel media adapters are not implemented yet.

---

## Assumptions

These are working assumptions, not approved business facts. They must be revisited when evidence is available.

| ID | Assumption | Impact if wrong |
|---|---|---|
| A-001 | All retailer contacts in the supplied workbook are synthetic and must never be dialed through a live provider. | A live call to a synthetic or real contact would be a serious safety and compliance failure. |
| A-002 | The initial deployment serves one organisation. | Multi-tenant isolation and administration would need additional work. |
| A-003 | Default timezone is `Asia/Kolkata` and default currency is `INR`. | Scheduling, quiet hours and reporting would be wrong. |
| A-004 | Mock telephony, voice, LLM and OMS adapters are sufficient for development and CI until provider reviews complete. | Real integration testing would be delayed. |
| A-005 | Dashboard values must come from persisted data; no placeholder metrics are displayed. | The product would misrepresent operational reality. |
| A-006 | Prototype SLA defaults are illustrative and will be replaced by business-approved values. | Operational reporting could be mistaken for contractual SLAs. |

---

## External dependencies

| ID | Dependency | Needed by | Status |
|---|---|---|---|
| E-001 | `data/raw/Marico_Synthetic_Data.xlsx` | Dataset inspection, ingestion, scenario tests | Present and imported (SHA-256 `AE0C07...`) |
| E-002 | India telephony, consent and recording compliance review | Live telephony adapter | Pending |
| E-003 | Telephony provider sandbox/account | Live telephony integration | Not selected |
| E-004 | Voice/STT/TTS provider sandbox/account | Live voice integration | Sarvam account/key available; browser path implemented |
| E-005 | LLM provider account and data-processing terms | Live AI conversations | Sarvam account available; terms review pending |
| E-006 | OMS/ERP integration contract | Production OMS adapter | Not selected |
| E-007 | Distributor inventory/reservation contract | Real inventory reservation | Not available |
| E-008 | Legal and privacy approval for call recording | Recording enablement | Pending |
| E-009 | Final deployment region and managed infrastructure | Production deployment | Pending |

---

## Unresolved items

| ID | Item | Current position | Owner / needed from |
|---|---|---|---|
| U-001 | Workbook inspection and row-count reconciliation | Completed in `docs/reports/phase-3-readiness.md`; workbook present and imported | Project owner |
| U-002 | GST-inclusive vs GST-exclusive billing price | Not assumed; orders carry `tax_status='unresolved'` | Business/finance |
| U-003 | Live telephony provider and India compliance | No provider selected; telephony remains mock | Business/compliance |
| U-004 | Live voice provider and realtime transport | Sarvam browser voice implemented; PSTN transport pending | Engineering/business |
| U-005 | LLM provider, model and data residency | Sarvam-105B-conversations used for the prototype; data-processing review pending | Engineering/security |
| U-006 | OMS request/acknowledgement contract | Simulated adapter only | Marico/ERP owner |
| U-007 | Real distributor stock reservation | Soft reservation ledger only | Distributor integration owner |
| U-008 | Official callback/complaint SLAs | Prototype defaults only | Operations |
| U-009 | Recording policy and legal approval | Recording disabled | Legal/privacy |
| U-010 | Final deployment region | India preferred; configurable | Infrastructure owner |
| U-011 | SSO and enterprise identity | Deferred; local auth planned | IT/security |
| U-012 | Dataset language distribution | Requires workbook inspection | Project owner |

---

## Change process

1. Add or amend a decision in this log.
2. State the rationale and any unresolved dependency.
3. Update affected architecture documents and ADRs.
4. Do not implement a contradictory behaviour without an approved decision.
5. Record discrepancies and deviations in milestone reports.
