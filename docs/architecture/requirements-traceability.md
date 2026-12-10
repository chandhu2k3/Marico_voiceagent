# Requirements Traceability

- **Source:** `docs/Marico_Candidate_Challenge (002).docx` (company brief) and the user’s confirmed business rules.
- **Status:** Prototype implemented; production items marked as such.
- **Last updated:** 2026-12-10

## 1. Functional capabilities

| # | Requirement | Implementation | Evidence / test |
|---|---|---|---|
| F-01 | Two-way conversational voice interface | Browser mic → WebSocket PCM16 → Sarvam STT → LLM → Bulbul TTS → browser audio | Live audio test; `voice-architecture.md` |
| F-02 | Initiate an outbound conversation | Operator selects a retailer and starts a browser voice session; agent opens with a greeting | `POST /voice/sessions`; UI Start voice call |
| F-03 | Retailer identification | Greeting asks if this is the mapped retailer; `verify_identity`; purchase history gated | R002 identity flow; tool 403 when unverified |
| F-04 | Preferred-language communication | 11 Bulbul voice languages; Saaras auto-detect; explicit language-name and script switching; prompt lists the supported set | Live Hindi, Gujarati and Telugu switch tests; `language` WebSocket event |
| F-05 | Current stock and replenishment requirements | Discovery prompt; `get_purchase_history` for suggestion; `get_inventory` before promising | R002 order flow |
| F-06 | Personalisation from purchase history | Last 12 purchase rows and recommended packs supplied to the agent after identity | `get_purchase_history`; turn 1 in test |
| F-07 | Product, pricing and pack questions | `search_products`, `get_inventory`, pack-level billing price, MRP reference | Price question scenario |
| F-08 | Understand quantities incl. colloquial | Quantity words and pack counts parsed; explicit pack size hints; no conversion | `order_hints`; P001 × 12 audio test |
| F-09 | Cross-sell / upsell | Prompt asks permission; Saffola suggestion after Parachute | Turn 3 in text test |
| F-10 | Capture and summarise order | Draft order, set/remove lines, authoritative summary injected into prompt | Order MRO-20261209-B30E28 |
| F-11 | Explicit confirmation | `confirm_order` requires confirmation text; forced confirm on explicit yes | Confirmed order + audit + outbox |
| F-12 | Structured order record | `orders` + `order_items` with retailer, distributor, SKU, pack count, price, status, hash | `GET /sales/orders/{id}` |
| F-13 | Distributor inventory awareness | Mapped distributor snapshot line; quantity validation; non-live warning | 134 packs P001; HTTP 409 oversell path |
| F-14 | Exception handling | Callback, complaint, DNC, escalation, unsupported-question prompt, provider-error events | Tools + scenario chips |
| F-15 | Outbound calling safety | Browser session only; `ALLOW_REAL_CALLS=false`; no number is dialed | Settings; UI disclaimer |
| F-16 | DNC suppression | Import creates active entries; session start rejects; removal is audited | R001 HTTP 409 |
| F-17 | Inbound caller identity | ANI match, duplicate review, provisional retailer, admin verification | `POST /sales/inbound/resolve`; 3 integration tests |
| F-18 | Human intervention | Barge-in stops audio; operator takeover pauses the agent; resume path | `tests/unit/test_voice_guards.py` |
| F-19 | Concurrent calls | Atomic per-organisation admission with a PostgreSQL advisory lock; one active call per retailer; `429`/`409` | `tests/integration/test_call_lifecycle.py` |
| F-20 | Order revision safety | A stale read-back cannot confirm a changed order; replay returns the same confirmed order | `tests/integration/test_order_revision.py` |
| F-21 | In-app notifications | Outbox consumer projects orders, callbacks, complaints, DNC and user events once into an org-scoped feed | `tests/integration/test_notifications.py` |
| F-22 | Campaign queue | Create from callable retailers or a filtered queue; start/pause/close; next member; call/member linkage | `tests/integration/test_campaigns.py` |
| F-23 | Unified operations dashboard | Queue, campaigns, telephony, retailers, inbound, callbacks, orders, playbooks, compliance, data quality and audit in one monochrome shell | `/admin`; screenshots in `.openchamber/screenshots/` |
| F-24 | Streaming TTS | Bulbul WebSocket, linear16 PCM, browser AudioContext; REST fallback | `voice-architecture.md` §6; live 2026-12-10 run |
| F-25 | Inbound DID bridge | Org-scoped number registry, Twilio webhook, signed media token, μ-law adapter, paced media frames, terminal status callback | `docs/architecture/telephony-provider.md`; number/API tests; local media-bridge smoke |
| F-26 | Agent routing and capacity | Least-loaded agent pool, per-agent ceiling, org admission cap 100 | `tests/integration/test_agents.py` |

## 2. Deliverables

| Deliverable | Where |
|---|---|
| A. Working prototype | `frontend` + `backend` running locally; live browser voice and order flow |
| B. Product/technology architecture | `docs/architecture/overview.md`, `voice-architecture.md`, `phase-3-domain-model.md`, `phase-3-erd.md` |
| Roadmap to 5 lakh outlets/day | `docs/presentation/marico-demo.md` scalability section; `voice-architecture.md` §10 |
| C. Business logic | Prompt + tools + deterministic guards; `docs/architecture/phase-3-domain-model.md`; `phase-3-implementation.md` |
| D. Business impact assessment | `docs/presentation/marico-demo.md` (qualitative + metric plan, no invented results) |
| E. Future roadmap | `docs/presentation/marico-demo.md`; `phase-3-open-decisions.md` |

## 3. Surprise scenarios

| Scenario | Handling | How to demo |
|---|---|---|
| Retailer switches Hindi → English | LLM switches language; TTS language detected from script | Say “Can you tell me the price in English?” |
| Out-of-stock product | `set_order_item` checks snapshot; agent offers alternative or callback | Ask for a 0-stock SKU or quantity above stock |
| Complaint about a previous order | `record_complaint` + escalation + human follow-up record | Scenario chip “Mera pichhla order galat aaya tha” |
| Quantity changed midway | `set_order_item` uses absolute pack count; order state authoritative | “Make it 6 packs instead” |
| “10 boxes instead of 10 pieces” | No box conversion; tools withheld and agent asks for sellable packs; server guard blocks a line | Say “10 box bhej do” |
| Refuses order but accepts callback | `record_callback`; no order created | “Abhi nahi chahiye, baad mein call karna” |

## 4. Evaluation weights

| Weight | Category | Prototype evidence |
|---:|---|---|
| 25% | Working prototype / completeness | Live browser voice, tools, order draft, confirmation, UI, DB persistence |
| 20% | Conversation quality / naturalness | Hindi greeting, short turns, personalisation, code-switch, barge-in |
| 20% | Business logic / personalisation | Purchase history, pack semantics, stock gate, confirmation, no tax invention, DNC |
| 15% | Technical architecture / integration | Modular monolith, typed tools, tenant isolation, audit, idempotency, outbox, WebSocket |
| 10% | Exception handling / reliability | Structured tool errors, callback/complaint/DNC, provider errors, typed fallback |
| 10% | Commercial thinking / scalability | Metric plan, cost levers, queue/telephony roadmap, 5-lakh-outlet capacity discussion |

## 5. Confirmed business rules

| Rule | Implementation |
|---|---|
| Distributor code + actual name, no invention | Code stored; name null with explicit `pending_authoritative_source`; UI warning |
| Product identity separate from SKU/pack | `products` + `product_packs` |
| Quantity = sellable packs | Pack-count fields, no base-unit conversion |
| 5-litre pack = quantity 1 | Enforced in prompt, tests and UI |
| No implicit conversions | No conversion table or inferred factor |
| GST configurable service boundary | `tax_status='unresolved'`; no rate/tax amount; boundary documented |
| Inventory as dated snapshots, not live | Immutable `inventory_snapshots`; UI warns 2026-11-20 |
| DNC suppressed by default | Import + session gate + audited removal endpoint |
| Organisation from auth | All queries use `principal.organization_id`; workbook rows cannot set it |
| Business invariants outside LLM | Stock, price, pack identity, confirmation, DNC in backend services |
| No real calls / recording | Telephony mock, recording disabled, browser-session disclosure |

## 6. Non-functional requirements

| Area | Prototype treatment |
|---|---|
| Latency | Measured per turn; simple turns ~0.56–0.97 s with streaming TTS, confirmation/read-back ~1.7–3.0 s; streaming STT is next |
| Reliability | One active call per retailer; stale-session recovery; structured provider errors; barge-in/takeover |
| Security | JWT auth, RBAC, tenant scoping, secrets server-side, no recording |
| Auditability | Audit events for orders, suppression, callbacks, complaints, call start, admin edits and inbound matches |
| Idempotency | Workbook SHA-256; order confirmation returns existing result |
| Observability | Per-turn latency metrics persisted; structured logs |
| Scale | Documented roadmap, not claimed for the prototype |
| Testability | 51-case golden set (`docs/testing/golden-set.json`); P0 voice cases are manual |
| Notifications | Outbox consumer writes an in-app feed; external channels are not implemented |

## 7. Known gaps vs the brief

- No PSTN outbound call is demonstrated; the brief allows an approved/simulated setup and a clearly identified browser fallback.
- Real OMS acknowledgement is simulated only.
- GST calculation is intentionally absent.
- Distributor master names and dialable contacts remain missing from the source.
- Streaming TTS is implemented; STT is still REST. The full voice matrix is not yet live-verified.
- The inbound DID bridge is implemented and locally smoke-tested (webhook → TwiML → media WebSocket → TTS), but no live provider account or public tunnel exists in this environment.
- Cross-sell is prompt-guided and deterministic, not a learned ranking or eligibility model.
- Campaigns are browser dialer queues; auto-advance works in the live console, but there is no unattended PSTN autodial, scheduling, quiet hours, assignment or external paging.
- The agent "load balancer" is least-active database routing; it is not an external network load balancer or a tested 100-call provider guarantee.
- Concurrency is atomic per database, but there is no load test or fair queue.
- Human takeover pauses the browser agent; it does not bridge a real human call.
- Notification outbox has an in-app consumer only; WhatsApp/Slack/email delivery is not implemented.
