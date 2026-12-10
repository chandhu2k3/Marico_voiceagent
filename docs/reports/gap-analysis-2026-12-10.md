# Gap Analysis and Golden-Set Review — 2026-12-10

- **Scope:** MARICO Intelligent Sales OS browser voice prototype
- **Inputs:** confirmed business rules, `docs/architecture/requirements-traceability.md`, `docs/architecture/call-lifecycle.md`, `docs/architecture/voice-architecture.md`, current code and tests
- **Golden set:** 54 cases, `docs/testing/golden-set.json`
- **Status vocabulary:** Working · Partial · Missing · Blocked (external input required)

## 1. Executive summary

The prototype is a credible end-to-end demo: a retailer is selected or resolved from an inbound number, the browser voice agent greets in the stored language, verifies identity, uses verified context and tools, captures an order, reads it back from persisted state, confirms it with audit and outbox evidence, and handles DNC, callbacks and complaints. One dashboard shell now covers the queue, live call, callbacks, orders, playbooks, compliance, data quality and audit, and an outbox consumer projects business events into an in-app notification feed.

It is **not** production-ready. The largest gaps are not code quality; they are external or policy gaps:

1. No PSTN number, consent process, quiet-hours policy or DLT/KYC.
2. Streaming TTS is implemented, but STT is still REST and confirmation/read-back latency has not been re-measured.
3. Language switching is only partial because STT is pinned to the stored code.
4. Concurrency admission is atomic, with a 100-call cap and per-agent ceilings, but there is no load test, fair queue or external notification channel.
5. Notifications stop at the in-app feed; nobody is paged by WhatsApp, Slack or email.
6. GST, distributor names, live inventory, shelf stock and the OMS contract remain unresolved.

The demo should present these as explicit boundaries, not as working production features.

## 2. Requirement scorecard

| Area | Status | Evidence | Gap |
|---|---|---|---|
| Auth, RBAC, tenant isolation, audit | Working | 94 tests, all queries organisation-scoped; cross-tenant and RBAC cases | SSO/enterprise identity deferred |
| Workbook ingestion, provenance, idempotency | Working | Import batch and row hashes; SHA-256 lock | Re-import stewardship policy |
| Retailer context and brief | Working | Profile, preferences, history, snapshot stock; preloaded brief | No live stock |
| Catalogue, packs, prices | Working | Product/pack separation; pack-count quantities | Price effective dating unresolved |
| Order draft, lines, read-back, confirmation | Working | Persisted summary, stale-read-back guard, replay-safe confirmation | Revision of a confirmed order still creates a new draft |
| DNC suppression | Working | Session gate, audited removal, active-entry UI badge | Removal governance/owner |
| Browser live voice | Working | Sarvam STT → LLM/tools → TTS; Hindi/Gujarati verified | No PSTN, no recording |
| Human barge-in | Working (browser) | Server stop control + browser queue flush; unit test | SIP warm transfer not implemented |
| Operator takeover | Partial | Browser takeover pauses the agent; unit test | No human SIP endpoint or handoff audio |
| Inbound caller identity | Partial | ANI lookup, duplicate review, provisional retailer, admin verify | Simulated ANI; no provider; no OTP |
| Concurrent calls | Working (single DB) | Org cap 100 by default; per-agent least-loaded pool and ceiling; atomic advisory lock; per-retailer guard | No load test; no fair queue/hold |
| Agent routing | Working (single DB) | Number → agent mapping or least-active pool; full pool returns busy | No external L7 balancer or round-robin weights |
| Language adaptation | Working (11 voices) | STT auto-detect, explicit name/script switching, TTS follows; Telugu switch live-verified | Seven configured voices not live-verified; code-mix accuracy |
| Latency | Partial | Streaming TTS first chunk 0.24–0.26 s; simple/order turn ~0.56–0.97 s; STT REST | Streaming STT; confirmation measurement |
| Dashboard | Working | One shell: Queue, Campaigns, Retailers, Inbound, Callbacks, Orders, Playbooks, Compliance, Data quality, Audit | Scheduling, assignment, analytics |
| Campaigns | Working (browser) | Audience excludes DNC; start/pause/close; next call; outcome tracking | No PSTN autodial, scheduling, quiet hours or retries |
| Callbacks and complaints | Working (in-app) | Due times parsed; scheduler alerts; claim/complete; **Call now**; complaints recorded | No automatic outbound callback dial |
| Busy-line handling | Working (message + callback) | Full agent pool creates a ~2 minute priority callback and spoken promise | Outbound callback execution depends on operator or future adapter |
| Notifications | Working (in-app) | Outbox consumer projects callbacks, complaints, orders, DNC, users | WhatsApp/Slack/email not implemented |
| Consent, quiet hours, frequency cap | Missing | Design only | Business policy and implementation |
| Wrong-retailer disposition | Partial | Prompt asks identity; no disclosure before verification | No enforced disposition + escalation policy |
| GST and tax | Blocked | `tax_status=unresolved` | Rates and inclusive/exclusive basis |
| Distributor legal names | Blocked | Code only, name null with status | Authoritative registry |
| Live inventory / reservation | Blocked | Dated snapshot only | Distributor integration |
| OMS submission | Blocked | Simulated only | OMS contract |
| Recording and consent | Blocked | Recording disabled | Legal/privacy approval |
| Scale to 5 lakh outlets/day | Partial | Roadmap documented | No load test or production queue |

## 3. Critical gaps and severity

| ID | Gap | Severity | Why it matters | Next action |
|---|---|---|---|---|
| G-01 | No live telephony/DID | P0 for production, accepted for demo | Inbound registry, webhook, media bridge, status callback and readiness are implemented; the local bridge smoke passes. No carrier account/tunnel yet | Twilio account + DID + public HTTPS/WSS tunnel, then a live call |
| G-02 | Consent, quiet hours, frequency cap missing | P0 | Outbound calling without these is not compliant | Implement pre-call eligibility from `call-lifecycle.md` |
| G-03 | Language coverage | P1 | Auto-detect and switching work, but seven voices are untested with a microphone | Live matrix for Tamil, Marathi, Kannada, Malayalam, Bengali, Punjabi, Odia |
| G-04 | Confirmation and STT latency | P1 for experience | TTS streaming fixed the biggest chunk delay; long read-backs and REST STT still add time | Streaming STT; measure confirmation; trim read-backs |
| G-05 | Concurrency and routing | P1 | Admission is atomic and agents have ceilings, but there is no load test or fair queue | Load test; Redis/provider admission for multi-region; hold message |
| G-06 | External notifications | P1 | In-app feed works; nobody is paged outside the console | WhatsApp/Slack/email adapter + escalation policy |
| G-07 | Human transfer | P1 | Takeover pauses the AI but cannot bridge a real human | SIP endpoint / softphone transfer |
| G-08 | Order revision after confirmation | P2 | Draft revision and replay safety are covered; a confirmed order still needs a new draft | Define revision/credit-note policy with OMS |
| G-09 | Error recovery on STT/TTS failure | P1 | The demo must not pretend success | Covered in code; add a live fault-injection test |
| G-10 | Campaign operations | P1 | Browser queue exists, but no scheduling, quiet hours, assignment or retry policy | Campaign scheduler, dispositions, agent assignment and analytics |
| G-15 | Callback auto-dial | P1 | Due callbacks and busy promises are queued, but the outbound call is not placed automatically | Consent-gated outbound Telephony adapter + retry policy |
| G-11 | Inbound identity assurance | P1 | ANI is a handset, not a person | OTP or registered code before history disclosure |
| G-12 | Authoritative data | Blocked | Names, GST, live stock cannot be invented | Business owners must supply sources |
| G-13 | OMS contract | Blocked | Confirmed orders do not reach fulfilment | Define request/ack and failure handling |
| G-14 | Recording/consent | Blocked | Cannot record or train on calls | Legal/privacy approval |

## 4. Latency

Measured locally on 2026-12-09 with Sarvam from this machine:

| Turn type | Observed | Target | Status |
|---|---:|---:|---|
| Greeting first audio | ~1.0–1.6 s | <1.5 s | Met |
| Identity / discovery | 0.7–1.3 s | <1.0 s | Mostly met |
| Order line | 1.9–2.6 s (2.54 s latest) | <1.5 s | Not met |
| Confirmation | 1.7–3.0 s | <1.5 s | Not met |
| Simple closing | ~0.95 s | <1.0 s | Met |

This iteration removes the follow-up `get_inventory` round after a successful `set_order_item` by returning the stock snapshot with the line result and withholding the tool for that turn. It also adds Sarvam Bulbul WebSocket streaming with browser PCM playback. A 2026-12-10 run measured TTS first chunk at 238–259 ms and turn-to-first-audio at 557–965 ms. STT remains REST with auto-detect; confirmation/read-back latency needs a fresh measurement.

## 5. Concurrency

One DID is not one call. The provider assigns a call/stream ID per leg, and each WebSocket session has its own runner, transcript, order context and TTS queue. Concurrent calls for different retailers are safe. The prototype rejects a second **active** call for the same retailer (`409 call_in_progress`), ignores stale active rows after 30 minutes, and enforces an organisation-wide cap (`VOICE_MAX_CONCURRENT_CALLS`, default 100) with `429 call_capacity_reached`.

Agent routing adds a per-agent ceiling: a DID can be mapped to one agent, or unmapped numbers route to the least-active active agent. The resolver counts active sessions inside the same advisory lock; a full agent is skipped and a full pool returns a busy TwiML message. `call_sessions.agent_id` records the assignment.

Admission is atomic: a PostgreSQL transaction advisory lock, keyed by organisation, serialises the stale-session cleanup, capacity count and insert. Two API workers sharing one database cannot both take the last slot. The integration suite starts two simultaneous sessions with a limit of one and asserts exactly one succeeds.

Not yet done:

- Load test at 100 simultaneous media streams.
- Fair queue or hold message instead of busy/hangup.
- Redis/external admission for multi-worker or multi-region deployments.
- Per-number rate limits and abuse controls.

## 6. What changed in this iteration

- Added server-authoritative barge-in: stop control, playback flush, late-audio discard.
- Added operator takeover (`takeover` WebSocket message) with a UI banner and resume path.
- Added one-active-call-per-retailer guard, stale-session handling, and tests.
- Made organisation capacity admission atomic with a PostgreSQL advisory lock, plus a concurrent integration test.
- Added a callback list API and an admin Callback inbox tab.
- Added call timer and callbacks KPI.
- Folded stock into the order-line tool result to remove a follow-up tool round.
- Split the first TTS chunk at ~30 characters to start playback sooner.
- Added a stale-read-back guard and replay-safe confirmation, with tests.
- Added an outbox consumer and the `notifications` table; callbacks, complaints, orders, DNC and user creation now appear in the in-app feed.
- Added language switching: explicit language-name/script detection, STT auto-detect and 11 Bulbul voices; Telugu switch verified live.
- Added typed interruption: a new line during playback stops audio before it is queued.
- Added the unified operations shell: Queue, Campaigns, Retailers, Inbound, Callbacks, Orders, Playbooks, Compliance, Data quality, Audit.
- Added browser-dialer campaigns: DNC-excluded audience, start/pause/close, next call, member outcome and live-console linkage.
- Added campaign auto-advance: when a call ends, the live console fetches the next member and starts it without a page reload.
- Added agent pool registration and least-loaded routing with per-agent concurrency ceilings.
- Added callback due-time parsing, a due-callback scheduler, due notifications, claim/complete and **Call now**.
- Added a busy-line promise: full agent pool creates a priority callback in about two minutes and says so.
- Raised the organisation admission default to 100 and documented the provider/worker limits.
- Made the entire site monochrome; amber/rose/emerald remain for alerts, failures and confirmed states.
- Added queue filters, a Call link that preselects the retailer, compliance view and data-quality view.
- Added tenant-isolation and RBAC golden assertions.
- Added a 54-case golden set with a validation test.
- Fixed the outbox claim race caused by app/database clock skew: claims now use the database clock.
- Suite is now 94 tests.

## 7. Recommended sequence

**Before the demo**

1. Run the golden P0 set, including barge-in and takeover with a live mic.
2. Verify Hindi and Gujarati order turns; label other languages as untested.
3. Exercise the admin provisional-retailer flow and the callback inbox.
4. Keep `PSTN OFF`, synthetic-data and GST-unresolved labels visible.
5. Do not claim streaming STT, live stock, GST or production concurrency; streaming TTS is measured.

**After the demo**

1. Live Twilio DID and public tunnel (webhook, media bridge and status callback are locally smoke-tested).
2. Streaming STT with partials and auto language detection.
3. Measure streaming TTS confirmation/read-back latency and trim the replies if needed.
4. External notification channels and escalation policy.
5. Consent, quiet hours, frequency cap and wrong-retailer policy.
6. Load test concurrency; add Redis/provider admission only when the deployment needs it.
7. Confirmed-order revision and OMS contract.
8. Authoritative distributor, GST, inventory and price-effective-date sources.

## 8. Limits of this review

- No live PSTN call was made or can be made from this environment; the inbound bridge was smoke-tested locally.
- Only Hindi and Gujarati were exercised end to end.
- No load test was run; concurrency claims are design-level plus unit/integration guards.
- Business facts that the source does not contain were not invented.

