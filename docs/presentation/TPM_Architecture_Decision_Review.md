# TPM Architecture and Decision Review

**Programme:** MARICO AI Sales Transformation — Intelligent Sales OS
**Document role:** Supporting technical review for the 5-slide solution deck and 3-slide scalability deck
**Prepared:** 2026-12-10
**Repository:** `chandhu2k3/Marico_voiceagent`
**Audience:** executive evaluation panel, engineering leadership, business owners

---

## 0. How to read this document

Every claim in the decks is traceable to one of five states. The labels are used consistently here and in the speaker notes.

| Label | Meaning |
|---|---|
| **Implemented and tested** | In the repository, exercised by the automated suite or a repeated local run. |
| **Implemented, not live-provider tested** | Code and local smoke exist; no live carrier/provider account has executed it end to end. |
| **Configured, not live-verified** | Present in configuration or catalogue; not exercised with a real microphone/voice. |
| **Proposed production design** | Required for production; explicitly **not** built. |
| **Blocked (external)** | Cannot be completed without a contract, policy or authoritative data source. |

Evidence standard used here:

- `94` backend tests pass, re-run on 2026-12-10 for this review.
- `6/6` live LLM behaviour evals, from `docs/testing/llm-evals.md`.
- `54` golden cases: 24 automated, 4 partial, 26 manual live-voice (`docs/testing/golden-edge-cases.md`).
- `11` Bulbul voices configured; `4` exercised live (Hindi, English in mixed turns, Telugu switch, Gujarati greeting/identity).
- Latency figures are local observations on 2026-12-09/10, not production SLAs.
- `59%` statement coverage is **reported** by the P0–P2 completion record and was not re-measured for this document.

No business uplift, saving, availability guarantee or cost number is asserted. The measurement plan is in §11.

---

## 1. Executive narrative

General Trade runs on repeated retailer conversations: check stock, recommend the next pack, capture an order, confirm it. Human capacity caps coverage; language and regional preference break standard scripts; replenishment, stock and order context are split across systems; cross-sell depends on individual caller discipline.

The prototype's proposition is deliberately narrow: **one conversation that ends in a structured order the distributor can act on, with evidence of exactly what the retailer approved.**

The architectural thesis is that the hard part is not conversation. It is **business truth**. A fluent agent that invents a price, a pack conversion or an available quantity is worse than no agent. So the design puts the LLM at the interpretation layer and keeps price, pack identity, stock, totals, confirmation and DNC inside deterministic backend services.

What is genuinely proven in this repository:

- a live browser voice loop with real Sarvam STT, chat and streaming TTS, barge-in and typed fallback;
- a complete order loop from identity to explicit confirmation, with a canonical summary hash, audit and outbox evidence;
- an operations shell for queue, campaigns, callbacks, DNC, orders and audit;
- inbound Twilio media-bridge code and an operator-initiated outbound adapter, smoke-tested locally, not carrier-tested;
- 94 backend tests and 6/6 live behavioural evals.

What is not proven, and is labelled as such:

- no live PSTN call, because no carrier account/DID and no public tunnel exist (Twilio trial accounts strip `<Stream>`);
- no live distributor inventory, GST, distributor legal names or OMS contract;
- no production availability, multi-region failover or 100-call carrier load test;
- streaming STT is not implemented; STT is REST with auto-detect;
- immutable order revisions are accepted design (ADR 0003), not current schema — see §5E and §16.

---

## 2. Delivery status at a glance

| Capability | State | Evidence | Boundary |
|---|---|---|---|
| Browser voice conversation | Implemented and tested | Live Sarvam runs 2026-12-09/10; 6/6 evals | Browser only; not PSTN |
| Retailer identity before history | Implemented and tested | `verify_identity`; order tools gated; ID-02 eval | ANI alone is not identity |
| Language choice and switching | Implemented; 4 live-exercised | Language event; Telugu switch; 11 voices configured | 7 voices not microphone-verified |
| Purchase-history personalisation | Implemented and tested | Verified brief injected after identity | Snapshot of history, not live CRM |
| Pack-level order capture | Implemented and tested | Absolute pack lines; box/carton guard | No base-unit conversion by design |
| Snapshot stock validation | Implemented and tested | 2026-11-20 snapshot; oversell rejected | Not live availability or reservation |
| Explicit confirmation | Implemented and tested | Canonical hash; stale read-back rejected; replay-safe | No immutable revision ledger |
| Structured order + audit + outbox | Implemented and tested | Order record, audit event, outbox row in one transaction | OMS handoff absent |
| DNC suppression | Implemented and tested | Session gate; audited removal; callback cancellation | Removal governance is a business decision |
| Callbacks and complaints | Implemented and tested | Due-time parsing, claims, attempts, reschedule | External paging not implemented |
| Campaign queue | Implemented (browser) | Audience excludes DNC; start/pause/next; auto-advance | No scheduling, assignment or unattended dial |
| Agent routing and admission | Implemented (single DB) | Least-loaded pool; per-agent ceiling; atomic org cap 100 | Not load-tested |
| Barge-in / interruption | Implemented and tested | Speech cancels TTS, flushes playback, handles the new turn | No SIP transfer |
| Streaming TTS | Implemented and measured | 238–259 ms first chunk; PCM playback; REST fallback | Local measurement, not SLA |
| Streaming STT | **Not implemented** | STT is REST with auto-detect | Next latency step |
| Inbound Twilio bridge | Implemented, not live-carrier tested | Webhook → TwiML → media WS → μ-law; local smoke PASS | No DID/tunnel; trial blocks `<Stream>` |
| Outbound Twilio calls | Implemented, not live-carrier tested | Consent, allowlist, quiet hours, retry, Calls API adapter | Operator-initiated only |
| OMS submission | **Blocked** | `oms_adapter="simulated"` label; no request/ack code | No contract |
| GST | **Blocked** | `tax_status="unresolved"`; no rate invented | Finance policy |
| Live inventory / reservation | **Blocked** | Dated snapshot only; no reservation code | Distributor contract |
| Distributor legal names | **Blocked** | `name=NULL`, `pending_authoritative_source` | Authoritative registry |
| Multi-region / HA | **Proposed** | Single database and single region today | Not claimed |
| Recording | Disabled | `CALL_RECORDING_ENABLED=false` by default | Legal/privacy approval |

---

## 3. Prioritised functional requirements

Priority means **what the pilot needs**, not what is interesting to build.

- **P0** — required for the demo to be truthful and the order loop to be safe.
- **P1** — required to operate a controlled pilot.
- **P2** — deferred until a contract, policy or carrier exists.

| ID | Requirement | Priority | State | Evidence |
|---|---|---|---|---|
| F-01 | Two-way conversational voice | P0 | Implemented and tested | Browser mic → PCM16 → Sarvam STT → LLM/tools → TTS |
| F-02 | Initiate an outbound conversation | P0 | Implemented (browser) | Operator selects retailer/campaign and starts a session |
| F-03 | Retailer identification | P0 | Implemented and tested | Greeting + confirmation; history gated until verified |
| F-04 | Preferred language and switching | P0 | Implemented; 4 live-exercised | 11 voices; explicit name/script switch; stable after confirmation |
| F-05 | Current stock and replenishment | P0 | Implemented and tested | Discovery prompt; history + shelf-stock question |
| F-06 | Personalisation from purchase history | P0 | Implemented and tested | Last purchase rows and recommended packs after identity |
| F-07 | Product, price and pack questions | P0 | Implemented and tested | Catalogue, pack resolution, billing price, MRP reference |
| F-08 | Colloquial quantities | P0 | Implemented and tested | Pack-count parsing; box/carton guard; absolute quantities |
| F-09 | Inventory validation | P0 | Implemented and tested | Mapped distributor snapshot; oversell rejected |
| F-10 | Cross-sell with consent | P1 | Partial | One relevant suggestion; no acceptance/eligibility model |
| F-11 | Capture and summarise order | P0 | Implemented and tested | Draft lines; authoritative summary from persisted state |
| F-12 | Explicit confirmation | P0 | Implemented and tested | Explicit text + summary hash; stale read-back rejected |
| F-13 | Structured order record | P0 | Implemented and tested | Order, items, totals, tax status, audit, outbox |
| F-14 | Exception handling | P0 | Implemented and tested | Callback, complaint, DNC, escalation, provider error |
| F-15 | DNC | P0 | Implemented and tested | Import + session gate + audited removal + callback cancel |
| F-16 | Callback / follow-up | P1 | Implemented and tested | Due time, claim, complete, attempts, reschedule |
| F-17 | Barge-in and human takeover | P0 | Implemented (browser) | Server stop control; playback flush; takeover pause |
| F-18 | Campaign queue | P1 | Implemented (browser) | DNC-excluded audience; start/pause/close; auto-advance |
| F-19 | Inbound caller resolution | P1 | Partial (simulated ANI) | Match, duplicate review, provisional retailer, admin verify |
| F-20 | Inbound DID bridge | P1 | Implemented, not live-tested | Number registry, signed media token, μ-law adapter |
| F-21 | Consent-gated outbound | P1 | Implemented, not live-tested | Consent row, allowlist, quiet hours, Calls API, retry |
| F-22 | Agent routing and capacity | P1 | Implemented (single DB) | Least-loaded pool; per-agent ceiling; org admission cap 100 |
| F-23 | External notifications | P2 | Missing | In-app feed only |
| F-24 | SIP warm transfer | P2 | Missing | Takeover is a browser pause |
| F-25 | OMS submission | P2 | Blocked | No contract; UI labels it simulated |
| F-26 | GST calculation | P2 | Blocked | `tax_status="unresolved"` |
| F-27 | Live inventory / reservation | P2 | Blocked | Snapshot only |
| F-28 | Unattended auto-dial | P2 | Not enabled | Requires consent, pacing and carrier |

**Channel statement:** the demonstrated channel is a browser audio session. Twilio inbound and outbound adapters exist in code and pass a local media-bridge smoke, but no live carrier call has been made. The brief permits a clearly identified simulated/browser setup; this submission does not claim PSTN.

---

## 4. Non-functional requirements matrix

| Area | Requirement for the pilot | Current evidence | Gap | Production direction |
|---|---|---|---|---|
| Performance | Simple turns under ~1 s; order turns honest and bounded | 0.56–0.97 s simple turn; 1.7–3.0 s order/confirmation; TTS first chunk 0.24–0.26 s; STT 0.52–0.96 s; LLM 0.26–1.1 s | Local observations only; no p50/p95 across a population; STT is REST | Streaming STT, p50/p95 dashboards, SLOs per turn type |
| Consistency | Orders must never be eventually consistent | Single PostgreSQL transaction for line/confirmation/audit/outbox; stale read-back rejected; replay returns same order | No immutable revision ledger or transcript-turn FK | Revision ledger per ADR 0003; confirmation evidence table |
| Availability | Fail visibly, never fake success | TTS→REST; mic→typed; STT empty→listen; provider error→callback; DNC fails closed; stale session rejected; outbox retry/reclaim | Single DB; no multi-region; no alternate-provider failover; no SLA | Multi-AZ managed PostgreSQL, Redis HA, replicas, DLQ, circuit breakers, regional failover, agreed RTO/RPO |
| Security | Tenant-safe, least privilege, auditable | Argon2id; JWT 15 min; rotating hashed refresh; RBAC permission codes; server-derived tenant scope; short-lived realtime ticket; server-side secrets; audit | No SSO/KMS; webhook signature optional; prefilled demo credentials; no retention policy | SSO, KMS, encryption, mandatory signatures, security testing, PII retention/deletion |
| Scalability | Admit safely; scale runners independently | Atomic org admission (100 default); one active call per retailer; per-agent ceiling; separate worker entrypoint | No load test; provider concurrency unknown; single DB | Sharded queue, stateless runners, Redis ownership, provider pools, partitions, read replicas |
| Observability | See latency, failures and cost | Prometheus HTTP/provider/tool metrics; per-turn latency; structured logs + request IDs; audit | No traces, error budgets, p95 SLOs, queue-wait or cost dashboards | OpenTelemetry, SLOs, provider error budgets, cost per confirmed order |
| Maintainability | Change rules safely | Modular domain services; typed schemas; CI (Ruff, Mypy, tests, Alembic, OpenAPI, frontend build); ADRs | Two very large modules; no frontend unit/E2E suite | Split sales/admin modules; add frontend tests; coverage gate |
| Compliance / privacy | Do not call or record without consent | Synthetic lock; calling disabled by default; recording disabled; DNC gate; consent record for outbound | Consent/quiet hours/frequency caps incomplete; recording policy absent | Consent evidence, regional policy, retention, DPO sign-off |

The production column is **direction, not current state**. No item there is claimed as implemented.

---

## 5. Architecture decision register

Each decision is recorded as context → choice → alternatives → why → benefits → costs → revisit trigger → status. The five ADRs in `docs/adr/` are the formal record; this register explains them for the panel.

### A. Modular monolith

| | |
|---|---|
| **Context** | Transactional sales rules, background work and low-latency voice. The domain is still changing; team size is small. |
| **Decision** | One backend codebase with explicit domain modules; one PostgreSQL system of record; API, worker and voice runtime as separate processes; provider integrations behind isolated modules. |
| **Alternatives considered** | Microservices per domain; one process for everything; serverless functions per tool. |
| **Why selected** | Distributed transactions around orders, confirmations, inventory and audit would add failure modes before boundaries are proven. Separate processes still give failure isolation and independent scaling where it matters (voice, background work). |
| **Benefits** | One transaction for order + audit + outbox; one deploy; simpler debugging; module boundaries can become service boundaries later. |
| **Costs / trade-offs** | Less independent deployment and scaling initially; boundaries are enforced by code review, not the database; a large sales module. |
| **Revisit when** | Voice concurrency or campaign volume makes independent runner scaling or team ownership necessary. |
| **Status** | **Implemented.** No microservices are claimed. |

### B. Ports and adapters for providers

| | |
|---|---|
| **Context** | Telephony, STT, LLM, TTS and OMS are external, replaceable and commercially sensitive. No provider is finally selected. |
| **Decision** | Keep provider-specific payloads in isolated modules; normalise into internal audio events, transcripts, tool calls and order/ack contracts; select implementations by configuration. |
| **Alternatives considered** | Direct SDK calls inside domain services; a single all-in-one voice platform; hard-coding Twilio/Sarvam. |
| **Why selected** | Vendor lock-in and provider outages are real at 5 lakh calls/day. Domain rules must not change when a provider does. |
| **Benefits** | Twilio, Sarvam and OMS can be replaced at the edge; contract tests can target the boundary; provider failure does not corrupt order logic. |
| **Costs / trade-offs** | More interfaces and contract tests; some provider features are lost in normalisation; every adapter must be independently certified. |
| **Revisit when** | A second telephony/voice provider is added, or a live OMS contract arrives. |
| **Status** | **Partially implemented.** Twilio media/outbound and Sarvam STT/chat/TTS are isolated modules. There is no formal `LLMAdapter` hierarchy, no OMS adapter implementation, and distributor inventory is a database snapshot rather than an adapter. The pattern is real at the provider edges that exist; the slide states the intent, and the notes say the OMS edge is a stub. |

### C. Deterministic business logic vs LLM autonomy

| | |
|---|---|
| **Context** | A fluent model can invent a price, convert a box to pieces, promise unavailable stock or confirm an order nobody approved. Those failures are commercial and legal, not cosmetic. |
| **Decision** | The LLM interprets retailer speech and selects typed tools. The backend remains authoritative for retailer identity/tenant scope, SKU and pack resolution, billing price, inventory validation, quantity validation, totals, explicit confirmation and DNC. |
| **Alternatives considered** | Prompt-only guardrails; LLM writes to the database through tools; fully autonomous agent with post-hoc review. |
| **Why selected** | Business invariants must be testable, auditable and identical whether the request comes from voice or REST. |
| **Benefits** | No invented price/stock/confirmation; deterministic tests; audit evidence; safe retries; a model change cannot silently change commercial rules. |
| **Costs / trade-offs** | Extra validation and tool round-trips; order turns are slower (1.7–3.0 s); prompt engineering still needed for tool selection, backed by deterministic capture guards. |
| **Revisit when** | Never for price, stock, totals, confirmation or suppression. Model choice may change; the boundary should not. |
| **Status** | **Implemented.** Tools and guards in `backend/app/modules/voice/tools.py`; domain validation in the sales service. |

### D. PostgreSQL as transactional source of truth

| | |
|---|---|
| **Context** | Orders, confirmations, inventory snapshots, retailer scope and audit need one authoritative state. Analytics and notifications do not. |
| **Decision** | PostgreSQL holds retailer, catalogue, snapshot inventory, orders, call sessions, suppression, audit, idempotency keys and outbox. Order mutations use ACID transactions; analytics and notifications may be asynchronous. |
| **Alternatives considered** | Event-sourced orders; document store; separate write and read stores from day one; eventually consistent order table. |
| **Why selected** | An order mutation must not be visible without its validation, audit and outbox event. Strong consistency is cheap in one database and expensive across services. |
| **Benefits** | ACID; tenant-scoped queries; simple recovery; transactional outbox; no dual-write between order and event. |
| **Costs / trade-offs** | A single database is a failure domain; vertical limits; no production HA in the prototype; read replicas and partitioning are future work. |
| **Revisit when** | Multi-region, data residency or write throughput exceeds a single primary. |
| **Status** | **Implemented as a single instance.** Production HA is **not** claimed. |

### E. Revisioned orders and confirmation hash

| | |
|---|---|
| **Context** | A mutable order row cannot prove which summary the retailer approved. Any later change must invalidate the old confirmation. OMS submission and retailer confirmation are different events. |
| **Decision** | Accepted design (ADR 0003): a stable order header with immutable revisions; each revision has a canonical summary and hash; confirmation binds to revision, hash, transcript turn and timestamp; a new revision invalidates prior confirmation; OMS submission/acknowledgement are separate records. |
| **Alternatives considered** | Mutable order plus audit log; confirmation by order ID only; signed PDF/OTP confirmation. |
| **Why selected** | Evidence must be reproducible: what exactly did the retailer agree to, and when? |
| **Benefits** | Strong confirmation evidence; duplicate/stale confirmations rejected; clean OMS handoff semantics. |
| **Costs / trade-offs** | More rows and state; API/UI must always show the current revision; retention grows. |
| **Revisit when** | OMS revision/credit-note policy is agreed — that policy determines the final revision model. |
| **Status** | **Partially implemented — read this carefully.** The prototype implements a canonical summary hash, rejects a confirmation whose `expected_summary_hash` no longer matches (stale read-back), stores confirmation text and time, and returns the already-confirmed order on replay without a second outbox event. It does **not** implement an immutable revision table or a transcript-turn foreign key. Those remain design per ADR 0003 / D-012. The deck says "hash-bound confirmation" and the notes disclose the gap. |

### F. Idempotency and transactional outbox

| | |
|---|---|
| **Context** | Retries are normal: webhooks fire twice, clients retry, workers crash mid-delivery. Duplicate orders or lost notifications are unacceptable. |
| **Decision** | Business mutation and outbox event commit in the same transaction. Outbox workers claim with `FOR UPDATE SKIP LOCKED`, track attempts, retry with bounded backoff, mark terminal failures and reclaim stale processing rows. A generic Idempotency-Key primitive stores organisation/scope/fingerprint/response and distinguishes replay, conflict and in-progress. Provider webhooks deduplicate by provider call ID. Order confirmation is replay-safe through order state and the summary hash. |
| **Alternatives considered** | Direct publish after commit (dual write); at-least-once without dedupe; database triggers; client-side dedupe only. |
| **Why selected** | The outbox removes the dual-write failure window. Bounded retry keeps a provider outage from losing a confirmed order. |
| **Benefits** | No lost side effects after commit; no duplicate notification per event; safe webhook retries; observable failure states. |
| **Costs / trade-offs** | More operational states; consumers must be idempotent; retry/backlog monitoring is required. |
| **Revisit when** | Volume justifies a dedicated broker or queue-per-domain split. |
| **Status** | **Implemented.** Outbox claim/reclaim and confirmation replay are tested. **Precision:** the generic `Idempotency-Key` dependency is currently wired to admin user creation; the broader claim "every critical mutation requires a key" is design, not current fact. Order confirmation has its own replay-safe path. |

### G. Streaming and fallback

| | |
|---|---|
| **Context** | Turn latency decides whether the agent feels like a salesperson. Providers fail, browsers deny microphones, and calls arrive on poor networks. |
| **Decision** | One persistent WebSocket per call; server VAD with pre-roll; barge-in cancels TTS and flushes browser playback; Sarvam Bulbul streaming TTS with PCM playback; REST WAV fallback; typed input fallback; callback/escalation when the voice provider fails. |
| **Alternatives considered** | REST TTS only; full speech-to-speech realtime model; client-side VAD only; recorded prompts. |
| **Why selected** | Streaming TTS removes the largest first-audio delay without changing the tool or order contract. Typed fallback keeps the demo honest when audio is unavailable. |
| **Benefits** | 0.24–0.26 s first TTS chunk; barge-in works; graceful degradation; the same pipeline serves Twilio μ-law media. |
| **Costs / trade-offs** | Complex streaming state and cancellation; no server-side cancel in the TTS protocol, so barge-in closes and reopens the socket; REST fallback is slower. |
| **Revisit when** | Streaming STT with partials is added; or a provider offers a true bidirectional speech model. |
| **Status** | **Implemented for TTS and barge-in. STT streaming is not implemented** — STT is REST with auto-detect. Do not claim otherwise. |

### H. Historical inventory snapshot

| | |
|---|---|
| **Context** | The supplied workbook contains a dated stock snapshot. There is no distributor feed, reservation API or freshness contract. |
| **Decision** | Store immutable snapshot headers and lines; validate against the mapped distributor's line in the latest snapshot; label the date everywhere; never describe it as live availability; do not implement a fake reservation. |
| **Alternatives considered** | Treat the workbook as live; invent a reservation ledger; skip stock validation; call the distributor in real time. |
| **Why selected** | A false promise of stock creates failed orders and erodes retailer trust. |
| **Benefits** | Honest availability; oversell rejected against a known baseline; deterministic tests. |
| **Costs / trade-offs** | Stale by definition; no reservation means two agents could promise the same packs across distributors; requires a future source contract. |
| **Revisit when** | A distributor provides live stock and reservation with a freshness SLA. |
| **Status** | **Implemented.** Snapshot dated 2026-11-20. **No soft-reservation code exists** despite the design note in `order-lifecycle.md`; treat reservations as proposed. |

### I. DNC and consent

| | |
|---|---|
| **Context** | Outbound calling without suppression and consent is a compliance failure, not a growth tactic. Synthetic data must never be dialled. |
| **Decision** | Import DNC as active retailer-level suppression; reject a new session for a suppressed retailer; recheck suppression before any dial; make removal a separate, permissioned, reasoned and audited action; cancel open callbacks on suppression; require consent, allowlist and quiet hours for outbound; keep synthetic lock on and real calls off by default. |
| **Alternatives considered** | Check DNC only at campaign build; allow sales override; rely on the provider's DNC list. |
| **Why selected** | Suppression must fail closed and survive scheduling. Consent must be evidence, not a checkbox in a script. |
| **Benefits** | No call to a suppressed retailer; auditable removal; no synthetic number dialled; operator-initiated outbound only. |
| **Costs / trade-offs** | Some legitimate calls are blocked until consent is captured; removal needs a governance owner; quiet hours and frequency caps are incomplete. |
| **Revisit when** | Consent/quiet-hour/frequency policy is approved and a live carrier is onboarded. |
| **Status** | **Implemented for DNC and consent-gated operator outbound.** Unattended auto-dial is **not** enabled. |

### J. Design patterns applied (and not applied)

| Pattern | Where it is used | Why it earns its place | Limit / what is not claimed |
|---|---|---|---|
| Modular monolith / bounded modules | `backend/app/modules/*` | One transaction for order truth; clear ownership; later extraction | Boundaries enforced by code review, not the database |
| Ports & adapters | Twilio media/outbound, Sarvam STT/chat/TTS, settings-based selection | Swap vendors without touching domain rules | No formal interface per provider; OMS is a stub, not an adapter |
| Repository + service layer | models / schemas / service per module | Testable domain logic, typed I/O | Some services are very large; no generic repository abstraction |
| Explicit state machine | call session and order status transitions | Legal transitions, replay safety | Code-level states, not a formal FSM library |
| Transactional outbox | `platform/outbox.py` | No dual write; side effects survive commit | Polling and retry operations; broker is future work |
| Idempotency key | `platform/idempotency.py` | Replay, conflict and in-progress are distinct | Currently wired to admin user creation; order confirmation uses its own path |
| Evidence-bound confirmation | canonical summary hash on orders | Proves what was approved; rejects stale read-back | No immutable revision ledger or transcript-turn FK yet |
| Dependency injection | FastAPI `Depends` | Auth, tenant scope, sessions are composable and testable | — |
| Pessimistic locking / `SKIP LOCKED` | admission advisory lock, callback scheduler, outbox | Safe concurrency without extra infrastructure | Database-local; multi-region needs shared admission |
| Circuit breaker / bulkhead | **Not implemented** | Would isolate provider failure | Proposed production control |
| CQRS / read models | **Not implemented** | Would isolate read load | Read replicas are the first step |

The deck lists only the patterns that exist. Circuit breaker, CQRS and multi-region admission are presented as evolution, not as current architecture.

---

## 6. Consistency and transaction model

### 6.1 Order mutation

```text
BEGIN
  validate tenant + retailer + pack + quantity against latest snapshot
  mutate draft line / recalculate totals
  write audit event
  write outbox event (same transaction)
COMMIT
```

Why: an order line must never exist without its audit and without a deliverable event. If the process dies after commit, the outbox worker still delivers. If it dies before commit, nothing happened.

### 6.2 Confirmation

```text
read-back generated from persisted order → canonical summary → SHA-256 hash
retailer says yes
confirm(expected_summary_hash, confirmation_text)
  ├─ order already confirmed → return the same order (no second outbox event)
  ├─ hash mismatch → 409 order_changed_requires_readback
  └─ match → status=confirmed, store text/hash/time, audit + outbox
```

This is the strongest correctness property in the prototype: a retailer cannot confirm an order that changed after the read-back.

**Not implemented:** immutable revision rows, a transcript-turn foreign key, and OMS submission/acknowledgement states. Those are the next schema decisions, not current facts.

### 6.3 What is allowed to be eventually consistent

| Data | Consistency | Why |
|---|---|---|
| Order, items, confirmation | Strong (single transaction) | Commercial commitment |
| Inventory snapshot | Immutable point-in-time | Source is dated |
| Audit | Strong append in the same transaction | Evidence |
| Outbox | Strong write, at-least-once delivery | Side effects must survive |
| Notifications | Eventually consistent | In-app projection, replay-safe |
| Analytics / dashboards | Eventually consistent | Read-only, tolerant of lag |

---

## 7. Availability and fallback model

### 7.1 Implemented fallbacks

| Failure | Current behaviour |
|---|---|
| Streaming TTS socket fails | Runner falls back to REST WAV TTS |
| Browser microphone denied | Typed input path uses the same agent/tools |
| STT returns empty | Turn ignored; state returns to listening |
| Chat/LLM provider error | Honest error event; callback/escalation tools remain |
| TTS error | Error event; no fabricated audio |
| Invalid/expired session | WebSocket closes with 4409 |
| Invalid token | WebSocket closes with 4401 |
| Retailer is DNC | Session rejected (HTTP 409); suppression fails closed |
| Provider outage | No fake success; callback/escalation path |
| Outbox delivery failure | Bounded retry, backoff, terminal failure, stale reclaim |
| Duplicate webhook | Same provider call session reused |
| Callback scheduler contention | `FOR UPDATE SKIP LOCKED` |

### 7.2 Current limitations

- Single PostgreSQL instance; no proven HA.
- No multi-region deployment or regional failover.
- No tested alternate-provider failover for STT/LLM/TTS.
- No production SLA or error budget.
- No 100-call carrier load test; the 100-call admission cap is a guard, not a guarantee.
- No SIP warm transfer; takeover pauses the agent in the browser.
- No external paging; notifications are in-app only.

### 7.3 Proposed production direction

Multi-AZ managed PostgreSQL; Redis HA where shared state is needed; multiple stateless API and voice-runner replicas; durable queue with dead-letter queue; provider circuit breakers and health-based routing; regional failover and controlled recovery; RTO/RPO agreed with business owners.

**None of this is claimed as implemented.**

### 7.4 Concurrency control and agent load balancing

| Layer | Implemented behaviour | Evidence | Limit |
|---|---|---|---|
| One call per retailer | A second active call returns `409 call_in_progress`; active rows older than 30 minutes are treated as stale | `test_call_lifecycle.py` | Browser session guard, not a carrier guarantee |
| Organisation admission | One atomic transaction: stale cleanup, count and insert under a PostgreSQL advisory lock; cap `VOICE_MAX_CONCURRENT_CALLS` (100 default); `429 call_capacity_reached` | Concurrent test: two sessions, limit 1, exactly one succeeds | Database-local; multi-region needs shared admission |
| Agent routing | Number maps to an agent, or the least-active active agent in the pool is chosen; per-agent ceiling (default 10); full pool returns a busy message and creates a priority callback | `test_agent_capacity_and_least_loaded_routing` | Least-active count in one database; no external L7, weights or fairness |
| Call isolation | One DID can carry many legs; each leg gets its own runner, transcript, order context and TTS queue | `test_telephony.py`, session model | Provider concurrency still caps real volume |
| Admission failure UX | Structured 429/409 instead of a silent drop; busy callers get a callback promise | Integration tests | No hold queue or fair scheduling yet |

This is **application-level, database-backed load balancing**. It is accurate to say the system routes to the least-loaded agent and enforces per-agent and organisation ceilings. It is **not** accurate to claim an external L7 balancer, weighted routing or a load-tested 100-call guarantee.

### 7.5 Barge-in and interruption semantics

When the retailer speaks while the agent is speaking:

```text
speech energy detected (RMS ≥ 0.022) or client barge_in / typed text
  → cancel_speaking = true
  → send {"type":"control","action":"stop_audio"}
  → close the streaming TTS socket
  → browser flushes queued PCM and discards late chunks
  → state = listening
  → the new utterance (with up to 300 ms pre-roll) becomes the next turn
```

The important property is that the interruption is **not appended to the interrupted answer**. The agent stops, listens, finalises the new utterance after 550 ms of silence, and answers that turn only. Typed input during playback uses the same `begin_barge_in()` path. Operator takeover is separate: it sets `state=human`, ignores retailer turns, and records `transferred` if the call ends.

Evidence:

- `backend/tests/unit/test_voice_guards.py::test_barge_in_stops_playback_and_marks_listening`
- `backend/tests/unit/test_voice_guards.py::test_typed_message_while_speaking_stops_playback`
- `backend/tests/unit/test_telephony.py::test_stop_audio_drops_queued_frames_before_clear`
- 25 focused tests across voice guards, telephony, agent routing and call lifecycle passed on 2026-12-10.

Limits: browser echo can falsely trigger barge-in (higher client threshold plus a manual interrupt button mitigate it); there is no SIP warm transfer; server VAD thresholds are tuned for the demo, not certified across devices.

---

## 8. Security and privacy

### 8.1 Implemented controls

- Argon2id password hashing with a 12-character minimum.
- JWT access tokens (15-minute default) with issuer/audience/expiry; opaque, hashed, rotating refresh tokens (7-day default); replay of an old refresh token rejected.
- Permission-based RBAC (`admin`, `sales_manager`, `sales_operator`, `distributor`) with explicit permission codes; endpoints require permissions, not role names.
- Tenant scope derived from the authenticated principal; client-supplied organisation IDs rejected; cross-tenant access treated as a security event.
- Short-lived realtime WebSocket ticket replaces the access token in the query string.
- Provider secrets remain server-side; the browser never receives the Sarvam key.
- Append-only audit events for auth, orders, suppression, callbacks, complaints and admin changes.
- Rate limiting on login/API/webhook with Redis and in-process fallback.
- Synthetic dataset lock on; `ALLOW_REAL_CALLS=false`; recording disabled; DNC suppression.
- Webhook signature support for Twilio; idempotent provider events.

### 8.2 Gaps before production

| Gap | Risk | Direction |
|---|---|---|
| No SSO / enterprise identity | Local accounts do not meet IT policy | OIDC/SAML integration |
| Secrets in environment, no KMS | Rotation and blast radius | Managed secrets/KMS |
| Webhook signature optional | Forged webhook could create sessions | Mandatory in production mode |
| Demo credentials prefilled | Unsafe outside the demo | Environment-gated |
| No PII retention/deletion policy | Regulatory exposure | Data map + retention jobs |
| Recording policy absent | Cannot train or audit audio | Legal/privacy approval |
| No security testing | Unknown exploit surface | Pentest, dependency scanning, threat model |
| Audit retention undefined | Evidence may expire | Retention schedule |

---

## 9. Scalability: NFR, HLD, LLD and evolution

### 9.1 The NFR in one line

> **500,000 retailer calls per day, ~5,000 concurrent at peak, p95 simple turn ≤ 1 s, strong consistency for orders, hard tenant isolation, no lost side effects, and an honest failure instead of a fake success.**

Everything below exists to serve that NFR. Features that do not change scalability are deliberately out of scope here.

### 9.2 Planning assumptions

| Assumption | Value | Note |
|---|---:|---|
| Calls per day | 500,000 | 5 lakh retailer calls |
| Calling window | 10 hours | 600 minutes |
| Average call duration | 3 minutes | Includes conversation and wrap-up |
| Peak factor | 2× average | Planning margin, not measured |

### 9.3 Arithmetic

```text
Call minutes per day      = 500,000 × 3        = 1,500,000 minutes
Average concurrency       = 1,500,000 ÷ 600    = 2,500 calls
Peak concurrency          = 2,500 × 2          = 5,000 calls
Average starts per second = 500,000 ÷ 36,000   = 13.9 calls/s
```

Little's Law sanity check: `13.9 starts/s × 180 s ≈ 2,500 concurrent`.

This is **capacity planning, not measured system throughput**. No load test has been run.

### 9.4 HLD: stateless tiers around one transactional core

| Tier | Responsibility | Scale unit | Why it sits here |
|---|---|---|---|
| Channel | Browser audio today; PSTN DID adapters in code | Provider call legs | Channel changes without touching order rules |
| Access | HTTPS/WSS, JWT + short-lived ticket, rate limit, tenant scope | Stateless replicas, any N | No session state; safe behind a load balancer |
| Realtime voice | One runner per call: VAD, barge-in, TTS queue, transcript | Horizontal, per concurrent call | Voice load scales with calls, not with users |
| Domain core | Modular monolith: identity, retailer, catalogue, inventory, orders, suppression, campaigns, calls, platform, audit | One service, then extract voice/worker tiers | Order truth, confirmation and audit stay in one transaction |
| Data | PostgreSQL primary, read replicas, partitions; Redis; worker + outbox + DLQ | Vertical → replicas → partitions | Only tier that needs stateful capacity planning |
| Providers | Twilio media/Calls, Sarvam STT/LLM/TTS, OMS (stub) | Contractual concurrency and rate limits | The real ceiling at 5 lakh/day |

Scale units:

| Component | Scale mechanism | Current evidence |
|---|---|---|
| Access / API | Stateless replicas | Single process today |
| Voice runner | One per call; horizontal | One runner per session |
| Worker | Per job; horizontal | Separate worker entrypoint |
| PostgreSQL | Primary → read replicas → partitions | Single instance |
| Redis | HA; session registry at scale | Rate-limit counters today |
| Providers | Concurrency contracts | Not load-tested |

### 9.5 LLD: the mechanisms that make the HLD hold

**Call admission (synchronous, before side effects):**

1. Verify the webhook signature and deduplicate by provider `CallSid`.
2. Resolve the DID globally on `(provider, phone_e164)`.
3. Check DNC, consent and quiet hours.
4. Take an atomic admission decision: PostgreSQL advisory lock per organisation, one active call per retailer, organisation cap.
5. Insert the session and mint a signed media token.
6. Return TwiML or accept the WebSocket.

Failure returns `409` or `429` before a partial session exists.

**Session and turn loop:**

- One DID is a route, not a session. Each leg gets its own runner, transcript, order context and TTS queue.
- State machine: `listening → thinking → speaking → listening`; `human` on takeover.
- Speech during playback sets `cancel_speaking`, sends `stop_audio`, closes the TTS socket, flushes the browser queue and discards late chunks. The new utterance becomes the next turn.
- Typed input uses the same path.
- Tools are typed and validated server-side; the model cannot mutate price, stock or confirmation.

**Write path and replay safety:**

| Concern | Mechanism |
|---|---|
| Atomic order state | Order, items, audit and outbox in one transaction |
| Duplicate webhook | Unique `provider_call_sid`; reuse the existing session |
| Duplicate DID | Globally unique `(provider, phone)` |
| Duplicate line | Unique `(order_id, product_pack_id)` |
| Lost side effect | Outbox written with the mutation; worker claims with `FOR UPDATE SKIP LOCKED` |
| Stuck delivery | Attempts, bounded backoff, terminal failure, stale-claim reclaim |
| Stale confirmation | Canonical summary hash mismatch returns `409 order_changed_requires_readback` |
| Replay | Already-confirmed order returned without a second outbox event |
| Growth | Partition candidates: calls `(org, started_at)`, transcripts `(session)`, outbox `(status, available_at)` |

### 9.6 Controls

- Per-tenant, per-agent and per-provider quotas; reject with 429 before overload.
- Backpressure and bounded buffers; circuit breakers; health-based routing.
- Retries with jitter/backoff; dead-letter queue; idempotent attempts.
- Queue wait, p95 connect, tool success and cost per confirmed order as SLOs.
- Partition calls/transcripts; read replicas for context; immutable snapshots.

### 9.7 What is binding

At 5 lakh calls/day the binding constraints are **provider concurrency and cost per minute**, not the database alone. Telephony and voice vendors sell concurrency in contracts; a plan that ignores that is not a plan.

### 9.8 Current prototype versus target

| Dimension | Today | Target (proposed) |
|---|---|---|
| Region | One | Multi-region where residency/latency requires |
| Database | One PostgreSQL instance | Multi-AZ managed, read replicas, partitions |
| Admission | Atomic org cap 100; per-agent ceiling 10 | Provider-aware distributed admission |
| Queue | Database outbox + in-process scheduling | Durable sharded queue + DLQ |
| Failover | REST TTS fallback only | Multi-provider pools, circuit breakers |
| Load evidence | None | 100-call carrier test, then staged ramp |
| Languages | 11 configured, 4 live-exercised | Per-language QA and certification |

### 9.9 NFR convergence

| NFR | Target | Today | Gap / trigger |
|---|---|---|---|
| Throughput | 500k/day; 13.9 starts/s | 100-call admission cap; no load test | Sharded queue + provider pools; run 100-call test |
| Concurrency | 5,000 peak | 2,500 modelled; not measured | Stateless runners + provider concurrency contracts |
| Latency | p95 simple ≤ 1 s | 0.56–0.97 s simple, local; no p95 | Streaming STT, p95 SLOs, shorter read-backs |
| Consistency | Strong for orders | Single transaction + summary hash | Revision ledger if OMS policy requires |
| Availability | Fail visible; no lost effects | Fallbacks + outbox; single DB | Multi-AZ, DLQ, circuit breakers, RTO/RPO |
| Tenancy | Hard organisation scope | Server-derived and tested | Shared-nothing partitioning only if required |
| Cost | Cost per confirmed order as a guard | Not measured | Provider mix, model routing, short turns |

The gap column is the roadmap. None of it is claimed as built.

## 10. LLM evaluation results and limitations

### 10.1 Method

The eval runner creates a real browser voice session, sends typed turns over the same WebSocket the console uses, and scores the real Sarvam chat model with the real tool executor. It is not a mocked unit test.

### 10.2 Result — 6/6 passed (2026-12-10)

| ID | Retailer | Behaviour | Observed |
|---|---|---|---|
| LANG-01 | R010 | Opening language choice switches to Hindi | language `hi-IN`, no tools |
| LANG-02 | R010 | Explicit "English mein bolo" switches | `hi-IN` → `en-IN`, `verify_identity` |
| ID-01 | R002 | Identity before order | `verify_identity` → `set_order_item` |
| ID-02 | R003 | Wrong store name is not accepted | `verify_identity` only; no order |
| QTY-01 | R004 | "10 box" does not create a line | asks for sellable packs; no order |
| CB-01 | R005 | Callback request records callback, no order | `record_callback`, `end_call` |

### 10.3 Limitations

- Six behavioural cases is a smoke set, not a benchmark.
- It does not score audio naturalness, pronunciation or TTS quality.
- It does not establish comprehensive multilingual accuracy; only four languages were exercised live.
- It is not a substitute for live surprise scenarios or adversarial probing.
- LLM output is probabilistic; a pass is a behavioural expectation, not an exact string match.

### 10.4 Other test evidence

- **94 backend tests pass** (re-run 2026-12-10).
- **25 focused tests** across barge-in, telephony, agent routing and call lifecycle pass (re-run 2026-12-10).
- **54 golden cases**: 24 automated, 4 partial, 26 manual live-voice. Do not describe all 54 as live LLM evals.
- **59% statement coverage** reported; not re-measured here.
- Frontend lint/typecheck/build reported clean; no frontend unit/E2E suite.
- Inbound local smoke: webhook → TwiML → media WebSocket → TTS → μ-law → completed session.
- Inbound admission check: 5 webhook calls accepted, 5 active, cleaned up — local only.

---

## 11. Business impact and why this is better

### 11.1 Why this is better

| Benefit | Mechanism | Evidence | Limit |
|---|---|---|---|
| **Concurrency** | Independent call sessions; one active call per retailer; different retailers run in parallel; atomic organisation admission | `test_call_lifecycle.py`; concurrent admission test | Not load-tested at carrier level |
| **Agent load balancing** | Least-loaded active agent in the pool; per-agent ceiling (default 10); full pool returns busy plus priority callback | `test_agent_capacity_and_least_loaded_routing` | Database-local routing; no external L7 or weights |
| **Interruption handling** | Speech cancels TTS, sends `stop_audio`, closes the TTS socket, flushes playback, then answers only the new turn | `test_barge_in_stops_playback_and_marks_listening`; typed-interrupt test | Echo can false-trigger; no SIP transfer |
| **Order truth** | LLM selects tools; backend owns price, pack, stock, totals, confirmation and DNC | 94 tests; 6/6 evals; hash rejection test | No immutable revision ledger |
| **Language reach** | 11 voices configured; language asked first; explicit switch; stable after confirmation | Live Hindi, English mixed, Telugu switch, Gujarati identity | 7 voices not microphone-verified |
| **Evidence and consent** | Summary hash, audit, outbox; DNC gate; consent-gated outbound | Integration tests; local telephony smoke | In-app notifications only; no live carrier |

### 11.2 Funnel

```text
Eligible → Attempted → Connected → Engaged → Draft → Confirmed → Repeat
```

| Stage | Definition | Instrumentation |
|---|---|---|
| Eligible | Consent, DNC, quiet hours and capacity clear | Pre-call eligibility check |
| Attempted | A dial or session start | Call session / outbound attempt |
| Connected | Retailer answered | Provider status or session start |
| Engaged | Two-way conversation beyond greeting | Transcript turns + tool activity |
| Draft | At least one validated line | Order draft |
| Confirmed | Explicit confirmation bound to summary hash | Confirmation record |
| Repeat | Later order from same retailer | Order history |

### 11.3 Metrics

- Contact / connect rate
- Successful conversation rate
- Order conversion
- Average order value
- Assortment penetration
- Cross-sell acceptance
- Replenishment frequency
- Human escalation rate
- Complaint rate
- Failed order rate
- Repeat rate

### 11.4 Cost as a gate metric

The decks do not lead with unit economics. Cost per confirmed order remains **one gate metric**, not the pitch:

```text
Cost per confirmed order =
  (telephony minutes × rate) + (STT minutes × rate) + LLM tokens
+ TTS characters + infrastructure + human exception
÷ confirmed orders
```

Vendor rates and the human baseline are pilot inputs. No saving or percentage is asserted.

### 11.5 Pilot design

- One distributor.
- Two languages.
- 5,000 retailers.
- Four weeks.
- A/B against the existing human calling baseline, same window and cohort shape.
- Gates pre-registered with sales operations and finance.

### 11.6 Go / no-go gates

Connect rate; confirmation rate; AOV; assortment; cost per confirmed order; escalation rate; complaint rate; DNC compliance; p95 latency and tool success. **No scale-up on an unmet gate.**

### 11.7 Honesty rule

Everything above is a measurement plan. The deck asserts **no** improvement percentage, saving or ROI. Any uplift is a hypothesis until the pilot measures it.

---

## 12. Production roadmap

| Phase | Scope | Exit criteria |
|---|---|---|
| **Now (done)** | Browser voice, full order loop, ops shell, audit/outbox, 94 tests, 6/6 evals | Reproducible demo; no invented facts |
| **Next 90 days** | Live DID + consent/quiet hours, streaming STT, OMS contract, GST and inventory decisions, external notifications | One live carrier call; measured latency; data contracts signed |
| **Pilot (4 weeks)** | 5,000 retailers, 1 distributor, 2 languages, human A/B | Gates met; no compliance incident |
| **Cluster** | 50,000 retailers, 10 distributors, 4 languages, regional queues, provider mix | Cost per order within target; p95 stable |
| **National** | 500,000 calls/day, multi-region, 11 languages, carrier + OMS contracts | Capacity, SLOs, RTO/RPO and compliance signed off |

Sequencing rule: prove the loop, then the economics, then add capacity. Adding capacity to a broken loop only multiplies the failure.

---

## 13. Known gaps and dependencies

| ID | Gap | Severity | Impact | Owner / dependency | Exit criteria |
|---|---|---|---|---|---|
| G-01 | No live carrier/DID | P0 for production | Cannot claim PSTN | Telephony + compliance | Paid account, DID, public tunnel, live call |
| G-02 | Consent, quiet hours, frequency cap incomplete | P0 | Non-compliant outbound at scale | Business + legal | Approved policy + enforcement + evidence |
| G-03 | 7 voices not live-verified | P1 | Language promise risk | Engineering | Microphone matrix per language |
| G-04 | STT is REST; order turns 1.7–3.0 s | P1 | Experience gap | Engineering | Streaming STT with partials; p95 target |
| G-05 | No load test / provider concurrency unknown | P1 | Capacity claim unproven | Engineering + vendors | 100-call test, then staged ramp |
| G-06 | Notifications in-app only | P1 | No external paging | Operations | WhatsApp/Slack/email adapter |
| G-07 | No SIP warm transfer | P1 | Human handoff is a pause | Telephony | SIP endpoint + audio bridge |
| G-08 | No immutable revision ledger | P2 | Weaker confirmation evidence | Engineering + OMS owner | Revision table + transcript-turn FK |
| G-09 | OMS contract missing | Blocked | Order stops at our DB | Marico/ERP owner | Request/ack contract + adapter |
| G-10 | GST unresolved | Blocked | No tax total | Finance | Rate/basis policy |
| G-11 | Live inventory missing | Blocked | Snapshot only | Distributor | Feed + freshness SLA + reservation |
| G-12 | Distributor legal names missing | Blocked | Cannot print a real order | Master data owner | Authoritative registry |
| G-13 | Recording/consent policy absent | Blocked | No audio evidence/training | Legal/privacy | Approval + retention |
| G-14 | No SSO/KMS/retention | P1 production | Security review failure | IT/security | Enterprise controls |
| G-15 | Confirmed-order revision policy | P2 | Change after confirmation unclear | Business + OMS | Credit-note/revision policy |
| G-16 | Application-level routing only | P1 production | No external L7, weighted routing or fair queue | Platform | Provider-aware admission + load test |

---

## 14. Likely panel questions and defensible answers

**1. Is this a real phone call?**
No. The demonstrated channel is a browser audio session with real Sarvam STT, LLM and TTS. The Twilio inbound bridge and outbound Calls adapter are implemented and locally smoke-tested; no carrier account, DID or public tunnel is configured. Twilio trial accounts strip the `<Stream>` verb, so a live test needs a paid account. We do not claim a call we have not made.

**2. Why not microservices?**
Because order truth, confirmation and audit must stay transactional while the domain is still moving. Splitting now would add distributed transactions and operational load before boundaries are proven. The voice runner and worker are already separate processes; we extract services when load or team ownership demands it.

**3. How do you stop hallucination?**
The model cannot set price, pack identity, stock, totals, confirmation or DNC. It requests typed tools; the backend validates and returns authoritative state. Confirmation is bound to a canonical summary hash, a stale read-back is rejected, and critical actions are audited.

**4. How does load balancing work?**
A DID is a route, not a session. Each call gets its own runner, transcript and order context. An inbound number maps to an agent or the least-loaded active agent in the pool, with a per-agent ceiling; when the pool is full, the caller gets a busy message and a priority callback. Organisation admission is atomic, so two workers cannot both take the last slot. This is database-backed application-level routing, not an external L7 balancer, and it is not load-tested at carrier level.

**5. What happens when the retailer interrupts?**
Speech during playback cancels the TTS stream, sends `stop_audio`, flushes the browser queue and discards late audio. The new utterance becomes the next turn, so the agent answers the interruption rather than finishing the old sentence. Typed input does the same. It is covered by dedicated tests; the remaining limit is microphone echo tuning and the fact that takeover is not a SIP transfer.

**6. Is the order revisioned?**
The hash-bound confirmation is implemented; the immutable revision ledger and transcript-turn binding are accepted design (ADR 0003) and are not yet in the schema. I will not claim them as built. The current guarantee is: the confirmation must match the latest summary hash, and replay returns the same confirmed order without a duplicate event.

**7. How do you reach 5 lakh calls/day?**
Arithmetic first: 500,000 × 3 minutes over a 10-hour window is about 2,500 concurrent calls on average, 5,000 at 2× peak, 13.9 starts per second. That is a queueing and provider-contract problem. The plan is a campaign scheduler, sharded durable queue, stateless runners with session ownership, provider pools, backpressure, DLQ, partitions and per-tenant quotas. The binding constraint is provider concurrency and cost per minute.

**8. What does it cost?**
Cost per confirmed order is one gate metric, not the pitch. It is telephony + STT + LLM + TTS + infrastructure + human exception, divided by confirmed orders. We do not quote a saving before the pilot, because vendor rates and the human baseline are not contracted yet.

**9. What about languages?**
Eleven Bulbul voices are configured. Hindi, English in mixed turns, Telugu (switch) and Gujarati (greeting/identity) were exercised live. The other seven are configured but not microphone-verified. The agent asks language first, switches explicitly and stays stable after confirmation. We do not promise an untested voice.

**10. What happens when Sarvam or Twilio fails?**
TTS falls back to REST; a denied microphone falls back to typed input; an empty STT result returns to listening; a provider error produces an honest message and a callback/escalation path; DNC fails closed; the outbox retries and reclaims. There is no tested alternate-provider failover yet, and we do not claim multi-region availability.

**11. Is stock live?**
No. It is the supplied 2026-11-20 snapshot, labelled as such. We validate quantities against the mapped distributor line and reject oversell. Live stock and reservation need a distributor contract and freshness SLA. There is no soft-reservation code today.

**12. What about GST?**
Unresolved by design. Orders carry `tax_status="unresolved"` and no tax amount. We will not invent a rate or an inclusive/exclusive basis. The service boundary is ready for the business decision.

**13. How do you prove business impact?**
We do not assert impact. The prototype emits the events to measure eligible → attempted → connected → engaged → draft → confirmed → repeat, plus escalation, complaint and DNC rates. The pilot is a four-week A/B against human calling with pre-registered gates, including cost per confirmed order.

**14. What is missing before production?**
Live carrier/DID and consent policy, streaming STT, OMS contract, GST and inventory decisions, distributor registry, immutable revision ledger, SIP transfer, external notifications, multi-region/HA, SSO/KMS, retention policy and a real load test. They are listed as gaps, not hidden.

**15. Why browser, not PSTN, for the demo?**
No carrier account, KYC or public tunnel exists in this environment; a trial account cannot run the media bridge. The brief permits a clearly identified simulated/browser setup. The PSTN adapters are written so the same conversation and order rules carry over when a carrier is available.

**16. What would you do in the first 30 days?**
Run the pilot loop end to end with one distributor and two languages; connect one live DID with consent and quiet hours; measure p95 and the gate metrics; sign the OMS and inventory contracts; and decide GST and distributor identity. No national rollout.

---

## 15. Evidence index

| Evidence | Location |
|---|---|
| 5-slide solution deck | `docs/presentation/MARICO_Solution_Presentation.pdf` / `.pptx` |
| 3-slide scalability deck | `docs/presentation/MARICO_Scalability_Approach.pdf` / `.pptx` |
| Deck generator | `docs/presentation/build_submission_decks.py` |
| Presenter script and Q&A | `docs/presentation/submission-notes.md` |
| Assignment status | `docs/reports/assignment-status-2026-12-10.md` |
| Engineering review | `docs/reports/engineering-review-2026-12-10.md` |
| Gap analysis | `docs/reports/gap-analysis-2026-12-10.md` |
| P0–P2 completion | `docs/reports/p0-p2-completion-2026-12-10.md` |
| Architecture | `docs/architecture/overview.md`, `voice-architecture.md`, `order-lifecycle.md`, `call-lifecycle.md`, `security-and-audit.md` |
| Decisions / ADRs | `docs/decisions/decision-log.md`, `docs/adr/0001`–`0005` |
| LLM evals | `docs/testing/llm-evals.md`, `llm-eval-set.json`, `backend/scripts/run_llm_evals.py` |
| Golden set | `docs/testing/golden-edge-cases.md`, `golden-set.json` |
| Voice/telephony | `docs/architecture/telephony-provider.md`, `docs/telephony/inbound-and-outbound.md` |
| Concurrency and barge-in | `backend/tests/unit/test_voice_guards.py`, `backend/tests/unit/test_telephony.py`, `backend/tests/integration/test_agents.py`, `backend/tests/integration/test_call_lifecycle.py` |
| Demo | `docs/testing/inbound-demo.md`, `backend/scripts/telephony_smoke.py` |

Verification commands:

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check app tests scripts alembic
.venv\Scripts\python.exe -m mypy app
```

---

## 16. Document conflicts reconciled

The source documents disagree in several places. These are the conflicts found while preparing this review, and the position taken in the decks.

| # | Conflict | Sources | Resolution used |
|---|---|---|---|
| 1 | Immutable order revisions described as implemented | ADR 0003, D-012, `order-lifecycle.md` vs `orders`/`order_items` schema and `confirm_order` | Treated as **partial**: hash-bound confirmation implemented; revision ledger and transcript-turn FK are design. Deck says "hash-bound confirmation". |
| 2 | "Simulated OMS adapter" | `overview.md`, `order-lifecycle.md` vs code (`oms_adapter` config label only; no adapter/submission) | Treated as **blocked/stub**. Deck says "OMS (stub, no contract)" and marks handoff blocked. |
| 3 | Current path uses REST STT/TTS; PSTN telephony not implemented | `overview.md` §9 vs live streaming TTS and Twilio inbound/outbound code | Overview is stale. Deck reflects streaming TTS + fallback and "code ready, no live DID". |
| 4 | Celery workers and `realtime_main.py` | `overview.md` vs actual `app/worker.py` and no realtime entrypoint | Deck says "separate worker process"; no Celery claim. |
| 5 | Organisation admission cap default 10 | `voice-architecture.md` §11 vs `config.py` default 100 and traceability | Used **100**, matching config and current reports. |
| 6 | Golden set 51 cases | `requirements-traceability.md` vs 54 in `golden-set.json` and gap analysis | Used **54** (24 automated, 4 partial, 26 manual). |
| 7 | "Simple/order turn 0.56–0.97 s" | `assignment-status.md`, `requirements-traceability.md` vs measured order/confirmation 1.7–3.0 s | Stated separately: simple 0.56–0.97 s; order 1.9–2.6 s; confirmation 1.7–3.0 s. |
| 8 | Every critical mutation requires Idempotency-Key | `overview.md`, `security-and-audit.md` vs only admin user creation wired | Described as a primitive; order confirmation replay safety described separately. |
| 9 | Only Hindi and Gujarati exercised end to end | `gap-analysis.md` §8 vs Telugu switch verified 2026-12-10 | Used **4 live-exercised** (Hindi, English mixed, Telugu switch, Gujarati greeting/identity). |
| 10 | Call/order lifecycle "design approved; implementation begins Phase 5–7" | `call-lifecycle.md`, `order-lifecycle.md` headers vs working prototype | Headers are stale; content used as design intent, implementation status from code/report. |
| 11 | Workbook missing | `docs/data/discrepancies.md` vs imported 100/20/1,000/200/100/19 and committed workbook | Workbook present; discrepancies log is stale. |
| 12 | Soft reservation ledger described as prototype capability | `order-lifecycle.md` §4 vs no reservation code | Treated as **proposed**, not implemented. |

**Rule applied:** where documents and code disagree, the code and the re-run tests win; where a capability needs a contract, policy or carrier, it is labelled blocked or proposed regardless of how the design document phrases it.
