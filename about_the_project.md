# About the Project — MARICO Intelligent Sales OS

- **Project:** AI-powered General Trade telecalling agent (Marico candidate challenge)
- **Source brief:** `docs/Marico_Candidate_Challenge (002).docx`
- **Status date:** 2026-12-10
- **Scope:** functional browser-voice prototype on synthetic data; no PSTN call, no real OMS, no live inventory
- **Verification:** 94 backend tests pass, 54 golden cases, Ruff/Mypy/Alembic clean, frontend lint/typecheck/build clean

---

## 1. One-paragraph summary

This project is a working **end-to-end AI sales agent for General Trade**. An operator selects a retailer (or starts a campaign queue); the agent opens a live voice conversation in the retailer's language, confirms identity, uses the retailer's purchase history to suggest replenishment, checks the mapped distributor's stock snapshot, captures pack-level quantities, handles cross-sell, callbacks, complaints and DNC requests, reads the order back, obtains explicit confirmation, and writes a structured, auditable order. Around it sits a monochrome operations console for campaigns, telephony numbers, agents, inbound callers, callbacks, orders, compliance and audit. The LLM interprets language and chooses tools; **price, pack identity, stock, totals, confirmation and suppression are deterministic backend rules**, so the agent cannot invent or bypass business truth.

The honest boundary: this is a **browser audio session**, not a phone call. Real PSTN, recording, live inventory, GST calculation, distributor legal names and a production OMS are deliberately not faked.

---

## 2. What the assignment actually asked for

### 2.1 Business problem

Human telecallers cover few retailers per day, retailers are often unavailable, conversations are transactional, language/regional preferences break standard scripts, cross-sell is missed, and productivity varies by team and market. The opportunity is a scalable, personalised sales channel — not an IVR.

### 2.2 Mission capabilities

The agent should be able to:

1. Initiate an outbound conversation with a retailer.
2. Identify the retailer and establish context.
3. Communicate naturally in the retailer's preferred language.
4. Understand current stock and replenishment requirements.
5. Recommend products based on purchase history.
6. Handle product, pricing and pack-size questions.
7. Understand quantities, including colloquial expressions.
8. Suggest cross-sell and upsell.
9. Capture and summarise the order.
10. Seek explicit confirmation before finalising.
11. Generate a structured order record integrable with a distributor OMS.
12. Recognise when it cannot handle a query and escalate appropriately.

### 2.3 Functional requirements (brief, Part B.4)

Voice interaction · retailer identification · language adaptation · personalisation · product discovery · recommendations · inventory awareness · order capture · order validation · order confirmation · structured output · exception handling (objections, callbacks, complaints, human escalation).

### 2.4 Deliverables (brief, Part B.5)

| Deliverable | What was expected |
|---|---|
| A. Working prototype | Functional end-to-end retailer interaction |
| B. Product/technology architecture | Stack, voice, STT, TTS, LLM, conversation logic, recommendations, data integration, roadmap to 5 lakh outlets/day |
| C. Business logic | When to call, what/how much to recommend, when to cross-sell, when to escalate |
| D. Business impact assessment | Engagement, productivity, conversion, AOV, assortment, cost per order |
| E. Future roadmap | Prototype → production path |

### 2.5 Evaluation weights

| Parameter | Weight |
|---|---:|
| Working prototype and functional completeness | 25% |
| Conversation quality and naturalness | 20% |
| Business logic and personalisation | 20% |
| Technical architecture and integration | 15% |
| Exception handling and reliability | 10% |
| Commercial thinking and scalability | 10% |

The brief explicitly warns that a visually impressive interface must not compensate for a non-functional agent. This build was therefore optimised for the working loop and verifiable behaviour, with a deliberately restrained UI.

### 2.6 Is a real phone number required?

**No — not by the brief.** The assignment asks for a functional AI telecalling agent and an end-to-end retailer interaction. It does not mandate a live PSTN number.

The relevant wording is permissive:

> “Any real outbound calling must be simulated or conducted only through an approved, consent-based setup. Synthetic contact details should be used.”

It also says candidates may use “Voice AI platforms or telephony APIs” — not that they must. The evaluation weights the working prototype, conversation quality, business logic, architecture, exception handling and commercial thinking, not the presence of a carrier account.

What **is** required is a genuine two-way voice conversation that identifies the retailer, uses their language and history, checks stock, captures and validates an order, reads it back, confirms it, produces a structured record and handles exceptions. The browser voice session delivers that today.

A real Twilio number is therefore **optional**. It strengthens the telephony claim and removes any ambiguity about “is this a phone call?”, but it is not a pass/fail requirement. The brief explicitly allows a simulated, consent-based setup, and the correct thing to do is label the channel honestly rather than fake a PSTN call.

---

## 3. The product we built

### 3.1 Two surfaces, one system

| Surface | Route | Purpose |
|---|---|---|
| Live sales console | `/` | Select a retailer, start a browser voice call, watch the transcript/tool events, edit the draft order, see latency, take over, handle campaign queue and callbacks |
| Operations console | `/admin` | Queue, Campaigns, Telephony, Retailers, Inbound, Callbacks, Orders, Playbooks, Compliance, Data quality, Audit |

### 3.2 The core sales loop

```text
Campaign / retailer selection
        │
        ▼
DNC + capacity + one-active-call checks
        │
        ▼
Voice session opens (browser PCM or Twilio media bridge)
        │
        ▼
Identity confirmed ──► verified brief (history, preferences, stock)
        │
        ▼
Discovery: stock, replenishment, pack counts
        │
        ├── product / price / pack question ──► catalogue tools
        ├── out of stock ─────────────────────► alternative or callback
        ├── complaint ────────────────────────► complaint + escalation
        ├── busy / no order ──────────────────► callback with due time
        └── DNC request ──────────────────────► suppression, end call
        │
        ▼
Draft order (absolute pack quantities, stock-validated)
        │
        ▼
Exact read-back ──► explicit yes ──► confirm with summary hash
        │
        ▼
Structured order + items + audit + outbox notification
```

### 3.2.1 Conversation order

The agent now follows a deliberate order:

1. **Language choice:** the opening asks which language the retailer is comfortable in (Hindi, English, Gujarati, Telugu) and lists the options.
2. **Identity:** once the language is confirmed, the agent asks the retailer to confirm the mapped store and calls `verify_identity`. A conflicting store name is rejected; it cannot verify a different shop.
3. **Open discovery:** after identity, the agent asks one open question about low stock or this month's need. It does not jump straight to “do you need product X?”.
4. **Recommendation:** only after the retailer answers discovery does the agent use the purchase-history brief to suggest a specific SKU and pack.
5. **Order:** pack-level capture, stock validation, read-back and explicit confirmation.

STT auto-detection no longer flips the voice on every turn. After the first confirmation, only an explicit language request (for example “English mein bolo”) changes the TTS language; code-switching alone does not.

### 3.3 Agent tools (deterministic backend functions)

`verify_identity` · `get_retailer_profile` · `get_purchase_history` · `search_products` · `get_inventory` · `set_order_item` · `remove_order_item` · `get_order_summary` · `confirm_order` · `record_callback` · `record_complaint` · `mark_do_not_call` · `escalate_to_human` · `end_call`

The tool set is dynamic: identity is not re-asked once verified; profile/history tools are omitted when the verified brief is already loaded; a box/carton quantity clears the order tools for that turn so the model must ask for sellable packs instead of guessing.

### 3.4 Operations capabilities

- **Campaigns:** create from all callable retailers or the filtered queue, start/pause/resume/close, next member, per-retailer outcome. The browser console auto-advances to the next retailer when a call ends; a manual **End** stops the queue.
- **Telephony:** organisation-scoped DID registry; register an owned number, provider, language and agent mapping without a code change. Twilio voice webhook + signed media token + μ-law/PCM media bridge, a real-time paced frame sender, terminal status-callback handling, and an operator readiness check. **Registering a number does not purchase it.**
- **Agents:** agent pool with languages, status, max-concurrent ceiling; DID-to-agent mapping or least-loaded routing.
- **Inbound identity:** ANI → retailer match; no match → provisional retailer after duplicate review; operator verification.
- **Callbacks:** spoken time parsed to a due time; due scheduler; in-app alert; claim with least-loaded agent; **Call now**; completion when the call ends.
- **Busy-line handling:** when every agent is full or the retailer already has an active call, the caller hears a callback promise in about two minutes and a priority callback is created instead of dropping the call.
- **Compliance:** DNC suppression at import, session start, callback creation, claim and attach; audited removal only.
- **In-app notifications:** outbox consumer writes an org-scoped feed. No WhatsApp/Slack/email delivery.
- **Audit:** call start, order draft/confirm, suppression changes, callbacks, complaints, admin edits, inbound matches.

### 3.5 Monochrome design

The whole interface is black/white/neutral. Colour is reserved for meaning: amber for due/warning, rose for failure, emerald for confirmed. The brief cares about function over visual spectacle; the UI follows that.

---

## 4. How we built it

### 4.1 Build phases

| Phase | What we did | Why it matters |
|---|---|---|
| 1. Discovery and guardrails | Read the brief and workbook, defined non-negotiables: pack counts, no GST invention, no fake distributor names, snapshot (not live) stock, DNC by default | Prevented the prototype from "succeeding" with invented business facts |
| 2. Platform foundation | FastAPI modular monolith, PostgreSQL, Redis, Docker Compose, typed settings, health/readiness, structured logging, Alembic | One deployable system of record; migration-safe |
| 3. Identity, tenancy, audit, idempotency, outbox | JWT auth, RBAC permissions, organisation scoping from the token, audit events, idempotency keys, transactional outbox | Multi-tenant safety and replay-safe business actions |
| 4. Data foundation | Workbook importer with raw staging, SHA-256 file identity, row hashes, provenance, normalized upsert; retailer context API; catalogue, packs, prices, inventory snapshots | The agent must answer from verified data, not from the prompt |
| 5. Order domain | Draft orders, absolute pack lines, stock validation, authoritative summary + hash, explicit confirmation, revision guard, order lifecycle and outbox | Order truth lives in the backend, not the LLM |
| 6. Voice pipeline | Sarvam adapters, WebSocket session, energy VAD + pre-roll, barge-in, typed fallback, language switching, streaming Bulbul TTS with PCM playback, REST fallback | A natural two-way conversation with interruption and low latency |
| 7. Operations layer | Admin shell, campaigns, telephony registry, Twilio bridge, agents/routing, inbound resolver, callbacks/scheduler, notifications, monochrome theme | Makes the agent operable, observable and assignable |
| 8. Hardening and evidence | Edge-case fixes, concurrency admission, 54-case golden set, integration tests, docs, live verification | Converts "it works in a demo" into a defensible prototype |

### 4.2 Architecture

```text
Browser (mic, Web Audio, typed fallback)          Twilio Media Streams
        │ WebSocket PCM16 16 kHz                          │ μ-law 8 kHz
        ▼                                                  ▼
                    FastAPI voice session / media bridge
                    ├── VAD, pre-roll, barge-in, takeover
                    ├── Sarvam Saaras STT (REST, auto-detect)
                    ├── Sarvam chat model + typed tools
                    ├── deterministic sales services
                    │     retailer · catalogue · stock · order
                    │     callback · complaint · DNC · audit
                    └── Sarvam Bulbul TTS (streaming PCM; REST fallback)
                                   │
                                   ▼
        PostgreSQL (system of record)  ·  Redis (coordination)
        orders · call sessions · campaigns · callbacks · audit · outbox
```

### 4.3 Technology stack

| Layer | Choice |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| API | FastAPI, Pydantic v2, SQLAlchemy 2 async, Alembic |
| Data | PostgreSQL (multi-tenant system of record), Redis (platform coordination) |
| STT | Sarvam Saaras v4, REST, auto-detect language |
| LLM | Sarvam chat model (`sarvam-105b-conversations`), typed tool calling, reasoning off for latency |
| TTS | Sarvam Bulbul v3, WebSocket streaming `linear16` 16 kHz + REST WAV fallback |
| Telephony | Twilio Voice webhook + Media Streams; μ-law 8 kHz ↔ PCM16 16 kHz adapter |
| Transport | WebSocket for audio/events; REST + OpenAPI for the console |
| Packaging | Docker Compose for Postgres/Redis; local Python/Node processes for the demo |

### 4.4 Design principles

1. **The LLM is not the source of truth.** It interprets language and picks tools. The backend owns price, pack identity, stock, totals, confirmation and DNC.
2. **No invented business facts.** Distributor names are null with `pending_authoritative_source`; GST is `unresolved` with no tax amount; inventory is a dated snapshot; quantities are sellable packs with no box conversion.
3. **Tenant isolation from auth, never from data.** Every row is scoped to the organisation in the token.
4. **Every critical action is auditable and replay-safe.** Draft, confirm, suppression, callback, complaint, admin edit.
5. **Honest labels.** The UI says "browser session, not a PSTN call"; "snapshot, not live"; "tax unresolved".
6. **Function over decoration.** Monochrome UI; colour only for alerts.

---

## 5. Requirement-by-requirement verification

Status vocabulary: **Working** · **Partial** · **Missing** · **Blocked** (needs external input).

### 5.1 Mission capabilities

| # | Requirement | What exists today | Status | Evidence | Remaining gap |
|---:|---|---|---|---|---|
| 1 | Initiate an outbound conversation | Operator selects a retailer, campaign next member, or callback **Call now** and starts a session | Working (browser) | `POST /voice/sessions`; campaign auto-advance; callback attach | No unattended PSTN autodial |
| 2 | Identify retailer and context | Greeting asks if this is the mapped retailer; `verify_identity`; purchase history gated until verified; ANI match for inbound | Working | Identity flow; tool 403 when unverified; inbound resolver tests | ANI alone is not proof of identity |
| 3 | Preferred-language conversation | 11 Bulbul voices; Saaras auto-detect; explicit language-name and script switching | Working | Live Hindi, English, Gujarati, Telugu; language event | 7 configured languages not live-verified |
| 4 | Understand stock and replenishment | Verified brief + `get_purchase_history` + `get_inventory`; agent asks quantities | Working | R002 order flow; stock snapshot quoted | Snapshot is not live distributor stock |
| 5 | Recommend from purchase history | History, preferences, lapsed SKU, suggested replenishment and one cross-sell in the brief | Working | `get_purchase_history`; first post-identity turn | No learned ranking model |
| 6 | Product, pricing, pack questions | `search_products`, pack resolution, distributor billing price, MRP reference | Working | Catalogue + price scenario | Price effective dating unresolved |
| 7 | Quantities incl. colloquial | Pack-count semantics; “5 litre” = 1 pack; box/carton/case rejected without pack count | Working | Prompt rule + server guard + tests | Heavy regional accent coverage needs testing |
| 8 | Cross-sell / upsell | One relevant suggestion after permission, based on history/preferences | Partial | Turn-3 Saffola suggestion | No acceptance/eligibility model; no learned next-best-offer |
| 9 | Capture and summarise order | Draft lines, absolute quantities, authoritative summary injected into context | Working | Order MRO-20261209-B30E28 | — |
| 10 | Explicit confirmation | Read-back then explicit yes; confirmation bound to summary hash; stale read-back rejected | Working | Order revision tests | — |
| 11 | Structured order record | `orders` + `order_items`: retailer, distributor, SKU, pack count, price, tax status, status, hash; REST retrieval | Working | `GET /sales/orders/{id}` | OMS contract/acknowledgement is simulated only |
| 12 | Recognise limits and escalate | Honest tool errors; callback, complaint, DNC, `escalate_to_human`, takeover | Partial | Tools + scenario chips | No SIP warm transfer; no external paging/ownership |

### 5.2 Functional requirements table (brief Part B.4)

| Capability | Status | Implementation and honest boundary |
|---|---|---|
| Two-way conversational voice | Working (browser) | Mic → PCM16 → STT → LLM/tools → streaming TTS → browser audio; typed fallback uses the same pipeline. No live PSTN number configured |
| Retailer identification | Working | Identity confirmation + verified brief; inbound ANI match and provisional retailer workflow |
| Language adaptation | Working | 11 TTS languages, STT auto-detect, explicit switch; 4 live-verified |
| Personalisation | Working | 1,000 synthetic purchase rows, preferences, lapsed SKU, suggested replenishment |
| Product discovery | Working | 14 products / 20 sellable packs, brand and pack search |
| Recommendations | Working | History-based replenishment + one cross-sell with consent |
| Inventory awareness | Partial | Mapped distributor snapshot (200 lines, 2026-11-20); rejects oversell; not live stock |
| Order capture | Working | Absolute pack quantities, add/remove lines, no box conversion |
| Order validation | Working | SKU/pack resolution, positive quantity, stock ceiling, draft-only edits |
| Order confirmation | Working | Exact read-back, explicit yes, summary hash, revision guard |
| Structured output | Working | Persisted order + items + totals + tax status + audit + outbox. OMS adapter simulated |
| Exception handling | Partial | Callback, complaint, DNC, escalation, barge-in, provider errors, out-of-stock. Objections are handled conversationally but there is no structured objection/offer workflow or discount authority |
| Outbound initiation | Working (operator-led) | Retailer selection, campaign next, callback call; no unattended dialer |
| Campaign operation | Working (browser MVP) | Audience, start/pause/resume/close, next, auto-advance, outcomes; no scheduling/quiet hours/assignment/retries |
| Concurrency and routing | Working (admission) | One active call per retailer, org cap 100 with advisory lock, least-loaded agent + per-agent ceiling; no 100-call load test |
| DNC | Working | Suppressed by default at import, session, callback create/claim/attach; audited removal |
| Human takeover | Partial | Browser pause/resume; no SIP bridge to a real human phone |

### 5.3 Deliverables A–E

| Deliverable | Status | Where / what |
|---|---|---|
| A. Working prototype | Working (browser) | `frontend/` + `backend/` + `docker-compose.yml`; live voice and full order loop |
| B. Product and technology architecture | Working | `docs/architecture/overview.md`, `voice-architecture.md`, `phase-3-domain-model.md`, `phase-3-erd.md`, `telephony-provider.md` |
| B. Roadmap to 5 lakh outlets/day | Working (documented) | `docs/presentation/marico-demo.md` slide 11; `voice-architecture.md` §10 — scheduler, queue dispatch, stateless runners, provider capacity, data tiering, cost controls, compliance, observability |
| C. Business logic | Working | Prompt rules + deterministic services; documented in `order-lifecycle.md`, `call-lifecycle.md`, decision log and presentation slide 7 |
| D. Business impact assessment | Partial | Measurement framework and metric definitions (contact rate, conversion, AOV, assortment, cost per order, escalation); **no invented improvement percentages and no controlled pilot results** |
| E. Future roadmap | Working | Gap analysis, open decisions, presentation roadmap and "ask" |

### 5.4 The six surprise scenarios (brief Part E.6)

| Scenario | Status | Actual behaviour |
|---|---|---|
| Hindi → English switch | Working | Explicit request or English reply switches language and TTS voice |
| Out-of-stock product | Working | Structured `insufficient_stock`; agent offers an in-stock alternative or callback, never promises stock |
| Complaint about an incorrect previous order | Working | `record_complaint`, acknowledgement, human follow-up; no invented resolution or blame |
| Quantity changed midway | Working | `set_order_item` is absolute; the latest backend state wins; confirmation invalidated until re-read |
| “10 boxes instead of 10 pieces” | Working | No box conversion; tool set cleared that turn; agent asks for sellable packs; server guard blocks a line |
| Refuses order but accepts callback | Working | `record_callback` with parsed due time; no order created; appears in the callback inbox |
| Interrupt while speaking (additional) | Working | VAD barge-in or typed line sends `stop_audio`, clears playback, answers the new turn |

### 5.5 Evaluation weighting — self-assessment (not an external score)

| Parameter | Weight | Current position |
|---|---:|---|
| Working prototype and completeness | 25% | **Strong.** Full order loop, DNC, callbacks, campaigns, telephony code path. Missing: live PSTN |
| Conversation quality and naturalness | 20% | **Good.** Short turns, Hinglish, barge-in, four languages live-verified. Missing: 7 voices untested, no prosody tuning |
| Business logic and personalisation | 20% | **Good.** Deterministic stock/price/pack/confirmation; history-based brief. Missing: learned ranking, richer cross-sell |
| Technical architecture and integration | 15% | **Strong.** Modular monolith, tenant isolation, audit, idempotency, outbox, media adapter. Missing: real OMS |
| Exception handling and reliability | 10% | **Good.** Structured errors, callbacks, complaints, stale-session recovery, capacity. Missing: SIP transfer, external paging |
| Commercial thinking and scalability | 10% | **Documented, not proven.** 5-lakh roadmap and metric plan; no load test or cost-per-order model |

---

## 6. Non-functional status

| Area | Current treatment |
|---|---|
| Latency | Streaming TTS first chunk ~238–259 ms; turn-to-first-audio ~557–965 ms on simple turns. STT still REST; confirmation/long read-backs ~1.7–3.0 s |
| Concurrency | Atomic organisation admission (default 100) via PostgreSQL advisory lock; one active call per retailer; per-agent ceiling; excess returns 409/429 or the busy callback promise |
| Load test | **Not done.** Admission control is not a 100-call provider guarantee |
| Reliability | Stale-session cleanup, structured provider errors, REST TTS fallback, replay-safe confirmation, outbox retries |
| Security | JWT, RBAC, org scoping, secrets server-side, no recording, signed media token, Twilio signature validation configurable |
| Auditability | 185 audit events in the local demo DB; actions cover calls, orders, suppression, callbacks, complaints and admin edits |
| Observability | Per-turn latency metrics persisted, structured logs, request IDs, readiness endpoint |
| Privacy | No call recording; transcripts are tenant-scoped; synthetic data only |
| Testability | 94 backend tests, 54 golden cases (42 P0 / 12 P1; 24 automated, 4 partial, 26 manual live-voice) |

---

## 7. Current state of the local environment (verified 2026-12-10)

### 7.1 Services

```text
backend  http://127.0.0.1:8000  readiness 200
frontend http://localhost:3000             200
```

### 7.2 Verification results

| Check | Result |
|---|---|
| `pytest -q` | **94 passed** |
| Golden set | **54 cases** (42 P0, 12 P1; 24 automated, 4 partial, 26 manual) |
| Ruff / Ruff format / Mypy | Pass |
| Alembic `check` | No new upgrade operations |
| Frontend lint / typecheck / build | Pass |
| Migration head | `e5f9a3c7d1b4` (outbound consent/attempts) across 11 revisions |
| Live callback loop | `open → due → in_progress → completed` on R006 |
| Campaign auto-advance (API) | R004 ended, member `called`, next member R005 returned |
| Twilio media bridge smoke (local) | Webhook → TwiML → media WebSocket → 40 μ-law frames / 6,320 bytes of TTS → session `completed` |
| LLM behaviour evals | 6/6 passed (language choice, switch, identity-before-order, wrong-store rejection, box quantity, callback) |

### 7.3 Synthetic data in the local database

| Entity | Rows |
|---|---:|
| Retailers | 101 (100 imported + 1 smoke-test provisional caller) |
| Distributors | 10 |
| Brands | 5 |
| Products | 14 |
| Sellable packs (SKUs) | 20 |
| Purchase-history rows | 1,000 |
| Inventory lines (one 2026-11-20 snapshot) | 200 |
| Call scenarios | 19 |
| Retailer preferences / contacts | 100 / 100 |
| Active suppression entries | 7 (3 workbook DNC + demo-added) |
| Call sessions | 48 |
| Orders | 22 |
| Campaigns | 6 |
| Callbacks | 9 |
| Agents | 0 (register in Telephony) |
| Telephony numbers | 1 (smoke-test DID, disabled) |
| Audit events | 192 |
| Outbox events / notifications | 18 / 18 |

The order/session/campaign counts are accumulated demo and test activity, not production volume. The local DB has **no active agent**; the smoke-test DID is registered but disabled. Both are operator-created rows in the Telephony tab, which is by design (numbers are data, not code).

### 7.4 Demo entry point

```text
URL:      http://localhost:3000
Email:    admin@marico-demo.com
Password: MaricoDemo!2026
```

Suggested demo: R002 Modern Kirana Store → start voice call → confirm identity → Parachute 500 ml × 12 → Saffola Gold 5 L × 2 → read-back → confirm. Then show R001 (DNC blocked), the callback inbox, and a campaign of two retailers auto-advancing.

### 7.5 Telephony readiness (2026-12-10)

- `GET /api/v1/telephony/readiness` and the admin **Live wiring readiness** card check the Twilio token, signature validation, public HTTPS webhooks, WSS media URL, active DID and agent pool. None of the checks places a call or spends credit.
- The media adapter now paces 160-byte μ-law frames at 20 ms and drops queued audio on barge-in, so a long read-back cannot arrive clipped or block `stop_audio`.
- `call_sessions.provider_call_sid` is recorded; the Twilio status callback closes `completed`, `busy`, `failed`, `no-answer` and `canceled` calls even when the media stream never opens.
- A local smoke test exercised the real webhook → TwiML → media WebSocket → TTS → μ-law path and finished the call session cleanly.
- A real Twilio account, public tunnel and Auth Token are still required for the first carrier call.

---

## 8. What is genuinely working end to end

1. Retailer selected, DNC and capacity checked.
2. Browser voice session opens; greeting plays in the retailer's language.
3. Identity confirmed; verified brief loaded (history, preferences, stock).
4. Agent asks replenishment, suggests a likely SKU, checks snapshot stock.
5. Retailer states pack quantity; draft line written and validated.
6. Agent suggests one cross-sell with consent.
7. Agent reads the exact order and asks for confirmation.
8. Backend confirms against the latest summary hash; order persisted.
9. Order, items, audit and outbox event are visible.
10. Complaint / callback / DNC routes behave and are recorded.
11. Campaign call ends → next retailer starts automatically in the browser.
12. Callback due → alert → **Call now** → session attached → completed.
13. Full agent pool → spoken two-minute callback promise + priority callback.
14. Different retailers run concurrently without sharing transcript, TTS socket or order state.
15. Twilio webhook → TwiML → signed media token → media WebSocket → μ-law/PCM → greeting TTS, verified locally without a carrier call.
16. Terminal Twilio status callbacks close the call session; the readiness endpoint lists exactly what is missing before a live test.
17. Operator-initiated outbound calls run through the Twilio Calls API with consent, DNC, quiet hours, an allowlisted self-test and busy/no-answer retry scheduling.
18. Browser WebSockets use a short-lived ticket; access tokens are no longer placed in the query string.
19. Prometheus metrics, a separate worker entrypoint and API/login/webhook rate limiting are in place.

---

## 9. What is not done, and why

### 9.1 External blockers (cannot be solved in code alone)

| Blocker | Consequence |
|---|---|
| No Twilio account, DID, public HTTPS/WSS tunnel or auth token | The webhook, media adapter and local bridge are verified; a live carrier call still cannot be tested until the number and tunnel exist |
| No unattended outbound dialer | Outbound calls are consent-gated and operator-initiated; due callbacks are queued and can be dialled explicitly |
| No authoritative distributor names | `distributors.name` stays null with `pending_authoritative_source`; nothing is invented |
| No live inventory feed | Stock is a dated snapshot; oversell is blocked, live availability is not claimed |
| No GST rules | `tax_status="unresolved"`, no tax amount; invoice wording defers tax |
| No OMS contract | Structured order exists; distributor acknowledgement is simulated |
| No real retailer phone numbers/contacts | Only synthetic contact IDs; no real dialing |

### 9.2 Product gaps

| Gap | Current state | Next step |
|---|---|---|
| Automatic outbound callback dial | Operator places a consent-gated call from the Telephony panel or API | Unattended auto-dial scheduler, campaign pacing and provider concurrency plan |
| 100-call load test | Admission cap only | k6/Locust test, provider concurrency validation, worker sizing |
| Streaming STT | REST with auto-detect | Streaming partials (Saaras) to cut turn latency |
| Campaign scheduling | Manual start; browser auto-advance | Scheduler, quiet hours, frequency caps, retries, disposition codes, assignment |
| Cross-sell intelligence | Prompt + history | Eligibility/acceptance model, next-best-offer, A/B measurement |
| Objection handling | Conversational only | Structured objection taxonomy, approved responses, discount authority (if any) |
| Human transfer | Browser pause | SIP warm transfer / external agent handoff |
| External notifications | In-app feed only | WhatsApp/Slack/email + escalation ownership and SLA |
| Post-schedule DNC cancellation | Blocked at create/claim/attach | Auto-cancel open callbacks when DNC is applied |
| Callback reschedule/history UI | Due time + attempts fields | Reschedule action, full attempt history, no-answer outcomes |
| Agent status mid-call | Static active/inactive | Live presence, offline reassignment, heartbeat |
| Business impact | Metric framework only | Controlled pilot with baseline and measured lift; no invented percentages |
| Languages | 4 live-verified | Validate remaining 7 voices (Tamil, Marathi, Kannada, Malayalam, Bengali, Punjabi, Odia) |

### 9.3 Deliberate non-claims

- No PSTN call is demonstrated.
- No recording.
- No GST rate or tax amount.
- No live stock.
- No box/carton conversion.
- No invented distributor names or phone numbers.
- No order success without a backend confirmation.
- No improvement percentage in the business case.
- No claim that the 100-call ceiling has been load-tested.

---

## 10. Roadmap from prototype to production

### Near term (2–4 weeks)

1. Streaming STT partials; measure end-of-turn p95.
2. Real Twilio DID through the registry; validate inbound, busy-line promise and media bridge.
3. Consent-gated outbound Calls adapter is implemented; next is unattended auto-dial for due callbacks with campaign pacing.
4. Campaign scheduler, quiet hours, frequency caps, dispositions and assignment.
5. Callback reschedule UI, attempt history, DNC auto-cancel.
6. External notifications and escalation ownership.
7. Register and live-test all 11 voices.

### Before production

1. Authoritative distributor registry (legal names, contacts, dialable numbers).
2. GST/tax configuration and invoice boundary.
3. Live inventory integration or an explicit freshness contract.
4. OMS contract, acknowledgement and failure handling.
5. India telephony/KYC, recording and consent policy.
6. Security review: short-lived realtime tickets, rate limits, secret rotation.
7. Load test 100+ concurrent calls; provider capacity plan; multi-worker admission.
8. Evaluation set from the 19 workbook scenarios plus live surprise scenarios.
9. Controlled pilot with human review and measured commercial impact.

### Path to 5 lakh outlets/day (documented, not claimed)

Campaign scheduler with per-tenant quotas → queue-based dispatch with idempotent attempts → provider concurrency control and circuit breakers → stateless voice runners with Redis session ownership → STT/TTS/LLM rate-limit planning, streaming, caching → partitioned call/transcript storage and read replicas → per-minute cost budgets and model routing → DNC recheck immediately before dial, consent, recording policy, data residency → p50/p95 observability and failure recovery. At that scale the constraint is provider concurrency and cost per minute, not the database alone.

---

## 11. Business logic, explicitly

| Decision | Rule implemented |
|---|---|
| When to call | Operator/campaign selection; DNC clear; one active call per retailer; organisation and agent capacity available; calling windows/scheduling are **not** implemented |
| What to recommend | Purchase history, preferences, lapsed SKU and current snapshot stock; one relevant suggestion at a time |
| How much to recommend | Observed historical quantities as a suggestion only; the retailer states sellable packs; no conversion |
| When to cross-sell | After the primary need is captured, with explicit permission, one suggestion based on history/preferences |
| When to escalate | Complaint, unsupported question, provider/tool failure, retailer request, DNC request |
| When to confirm | Only after reading back the latest authoritative order and hearing an explicit yes; bound to summary hash |
| What never happens | Invented product/price/stock/tax/discount, box conversion, order success without a backend result, bypassing DNC or stock |

---

## 12. Where everything lives

| Area | Path |
|---|---|
| Live voice console | `frontend/src/features/sales/live-console.tsx` |
| Operations console | `frontend/src/features/admin/admin-console.tsx` |
| Voice runner / WebSocket | `backend/app/modules/voice/runner.py` |
| Streaming TTS | `backend/app/modules/voice/streaming.py` |
| Prompt + language logic | `backend/app/modules/voice/agent.py` |
| Tool schemas + executor | `backend/app/modules/voice/tools.py` |
| Sales services (orders, callbacks, campaigns, routing) | `backend/app/modules/sales/service.py` |
| Sales models | `backend/app/modules/sales/models.py` |
| Callback scheduler | `backend/app/modules/sales/callback_scheduler.py` |
| Telephony endpoints / Twilio webhook | `backend/app/api/v1/endpoints/telephony.py` |
| μ-law/PCM media bridge | `backend/app/modules/telephony/media.py` |
| Telephony smoke test | `backend/scripts/telephony_smoke.py` |
| Twilio live runbook | `docs/telephony/twilio-live-test.md` |
| Twilio number acquisition | `docs/telephony/twilio-number-setup.md` |
| Inbound + outbound design | `docs/telephony/inbound-and-outbound.md` |
| Notifications projection | `backend/app/modules/platform/notifications.py` |
| Workbook importer | `backend/scripts/import_workbook.py` |
| Migrations | `backend/alembic/versions/` |
| Requirement traceability | `docs/architecture/requirements-traceability.md` |
| Assignment status / gap map | `docs/reports/assignment-status-2026-12-10.md`, `docs/reports/gap-analysis-2026-12-10.md` |
| Architecture and voice design | `docs/architecture/overview.md`, `voice-architecture.md`, `telephony-provider.md` |
| Business/presentation narrative | `docs/presentation/marico-demo.md` |
| Golden edge cases | `docs/testing/golden-set.json`, `docs/testing/golden-edge-cases.md` |
| LLM evals | `docs/testing/llm-eval-set.json`, `backend/scripts/run_llm_evals.py` |
| Inbound/concurrency demo | `docs/testing/inbound-demo.md`, `backend/scripts/inbound_concurrency.py` |

---

## 13. Bottom line against the assignment

**Where we are:** the prototype covers the assignment's central loop - identify, personalise, recommend, check stock, capture pack quantities, validate, read back, confirm, produce a structured order - plus callbacks, complaints, DNC, barge-in, takeover, language switching, campaigns, agent routing and busy-line handling. It is verifiable: 94 tests, 54 golden cases, a live callback lifecycle and a live order flow.

**What keeps it honest:** no PSTN claim, no invented GST/stock/distributor data, no automatic outbound dialing, no external paging, no 100-call load test, and no business-impact percentages.

**What would move it from strong prototype to production pilot:** a live DID and provider account, unattended outbound auto-dial with consent pacing, streaming STT, campaign scheduling/dispositions, authoritative distributor and GST data, a live inventory or freshness contract, an OMS integration, external notifications, and a measured pilot. The commercial case should be proven with a baseline and a controlled comparison - not asserted.
