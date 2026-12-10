# Assignment Status and Gap Map — 2026-12-10

- **Source:** `docs/Marico_Candidate_Challenge (002).docx`
- **Scope:** browser voice prototype, synthetic data only, no PSTN
- **Status vocabulary:** Working · Partial · Missing · Blocked (external input)
- **Verification:** 94 backend tests, 54 golden cases, live Hindi/Telugu run on 2026-12-10

## 1. Verdict

The prototype covers the full assignment loop: identify a retailer, use their history, recommend products, check the mapped distributor snapshot, capture pack quantities, read back and confirm an order, and produce a structured record with audit and outbox evidence. It also handles DNC, callbacks, complaints, barge-in, takeover, language switching and a browser-dialer campaign queue.

**A live PSTN number is optional, not required by the brief.** Part F allows real outbound calling to be simulated or conducted through an approved, consent-based setup. The submitted channel is a browser voice session with real STT, LLM and TTS; the Twilio inbound bridge and consent-gated outbound Calls API are implemented and locally smoke-tested, but no carrier number is required for the functional demo.

It is not production-ready. The main external blockers are no PSTN number/consent policy, no live distributor inventory, unresolved GST, missing distributor legal names and no OMS contract. The main product gaps are streaming STT/TTS, a real human transfer endpoint, campaign scheduling/assignment and external notifications.

## 2. Languages the agent can speak

The voice stack uses Sarvam Saaras v4 for STT and Bulbul v3 for TTS. Bulbul supports 11 voices, and Saaras can transcribe 22 Indian languages plus English.

| Language | Code | TTS | STT auto-detect | Live verification |
|---|---|---|---|---|
| Hindi | `hi-IN` | Yes | Yes | Verified end to end |
| English (India) | `en-IN` | Yes | Yes | Verified in mixed replies |
| Telugu | `te-IN` | Yes | Yes | Switch + Telugu reply verified 2026-12-10 |
| Gujarati | `gu-IN` | Yes | Yes | Greeting and identity verified |
| Tamil | `ta-IN` | Yes | Yes | Configured, not live-verified |
| Marathi | `mr-IN` | Yes | Yes | Configured, not live-verified |
| Kannada | `kn-IN` | Yes | Yes | Configured, not live-verified |
| Malayalam | `ml-IN` | Yes | Yes | Configured, not live-verified |
| Bengali | `bn-IN` | Yes | Yes | Configured, not live-verified |
| Punjabi | `pa-IN` | Yes | Yes | Configured, not live-verified |
| Odia | `od-IN` | Yes | Yes | Configured, not live-verified |

**Why the earlier reply said “only Hindi or English”:** the prompt did not enumerate the supported languages, and a typed request had no language-switch detection. Fixed by:

- adding the explicit 11-language list to the prompt;
- detecting an explicit language name or script in the retailer turn;
- switching `ctx.language_code` before the next LLM call;
- using STT `language_code="unknown"` so the provider auto-detects the spoken language;
- synthesising the reply with the switched language;
- adding a system note that tells the model to switch immediately and never claim a Hindi/English limit.

Assamese is not offered here because Bulbul v3 does not synthesise it. Saaras can transcribe it, but the agent must not promise a voice it cannot produce.

## 3. Assignment functional requirements

| Requirement | Status | Evidence | Remaining gap |
|---|---|---|---|
| Two-way conversational voice | Working (browser) | WebSocket PCM, Saaras STT, 105B chat, streaming Bulbul TTS | No PSTN by default; DID bridge ready |
| Low-latency streaming | Working (TTS) | Bulbul WebSocket PCM, browser AudioContext; 0.24–0.26 s first TTS chunk | STT still REST |
| Initiate an outbound conversation | Working (browser + consent-gated PSTN) | Select retailer or campaign next; start browser session; or place an allowlisted/consented Twilio outbound call | No unattended auto-dial without an operator |
| Retailer identification | Working | Greeting + identity confirmation + verified brief | ANI alone is not identity |
| Preferred-language communication | Working (11 languages) | Language switch detects name/script; live Telugu test | 7 languages not live-verified |
| Current stock / replenishment | Working | History + mapped snapshot stock in the brief | Snapshot, not live stock |
| Product recommendation | Working | Recommended next SKU in brief; one cross-sell at a time | No learned ranking |
| Product, price and pack questions | Working | Catalogue and pack resolution tools | Price effective dating unresolved |
| Quantities and colloquial expressions | Working | Pack counts; boxes rejected without pack count | Accent coverage needs testing |
| Cross-sell / upsell | Partial | Prompt + one relevant suggestion | No acceptance/eligibility model |
| Capture and summarise order | Working | Draft lines, persisted read-back | — |
| Explicit confirmation | Working | Confirmation text + summary hash + stale-read-back guard | — |
| Structured order record | Working | Order, items, totals, tax status, audit, outbox | OMS contract missing |
| Escalation / exceptions | Working (in-app) | Callback, complaint, DNC, takeover, provider error | No external paging or SIP transfer |
| Campaign/queue operation | Working (browser MVP) | Campaign audience, start/pause/next, **auto-advance on call end**, call linkage | No scheduling, assignment or unattended auto-dial |
| Callback / follow-up | Working (in-app queue + PSTN) | Requested time parsed to due_at; due scheduler alerts; claim/complete; dashboard Call now; consent-gated outbound panel/API | Unattended auto-dial is not enabled |
| Busy-line handling | Working (message + callback) | All agents/busy line says callback in ~2 minutes and creates a priority callback | Unattended outbound callback dial is not enabled |
| DID/provider readiness | Working (code) | Number registry per org; Twilio webhook, signed media token, μ-law bridge; agent pool routing | No live Twilio account/DID configured |
| Agent load balancing | Working (database) | Least-active agent + per-agent ceiling; full pool returns busy | No external L7 balancer or multi-worker admission service |

## 4. Surprise scenarios in Part E

| Scenario | Status | How it behaves |
|---|---|---|
| Hindi → English switch | Working | Explicit request or English reply switches language; TTS follows |
| Out-of-stock product | Working | `insufficient_stock` from the snapshot; agent offers an alternative or callback |
| Complaint about a previous order | Working | `record_complaint`, acknowledgement, human follow-up; no invented resolution |
| Quantity changed midway | Working | `set_order_item` is absolute, not additive; read-back reflects the latest state |
| 10 boxes instead of 10 pieces | Working | Box/carton guard blocks the line and asks for sellable packs |
| No order but callback agreed | Working | `record_callback`; shows in the callback inbox |
| Interrupt the agent while it speaks | Working | VAD or typed line sends `stop_audio`, clears playback, answers the new turn |
| Ask for an unsupported language | Partial | Agent stays in a supported language and says so honestly |

## 5. Deliverables A–E

| Deliverable | Status | Where it lives |
|---|---|---|
| A. Working prototype | Working | `frontend/`, `backend/`, `docker-compose.yml` |
| B. Product and technology architecture | Working | `docs/architecture/overview.md`, `voice-architecture.md`, `security-and-audit.md` |
| B. Roadmap to 5 lakh outlets/day | Working (documented) | `docs/presentation/marico-demo.md` slide 11; `voice-architecture.md` §10 |
| C. Business logic | Working | `docs/architecture/order-lifecycle.md`, `call-lifecycle.md`, decision log, prompt + deterministic tools |
| D. Business impact assessment | Partial | Presentation has metric plan; no controlled A/B or cost model |
| E. Future roadmap | Working | `docs/reports/gap-analysis-2026-12-10.md`; decision log |

## 6. Dashboard and campaign status

Implemented in the single operations shell:

- **Queue:** callable-only filter, search, language filter, DNC blocked rows.
- **Campaigns:** create from all callable retailers or the filtered queue; start, pause, resume, close; next queued call; campaign detail with per-retailer status.
- **Call linkage:** a campaign call opens the live console with retailer, campaign and member IDs; the member becomes `calling`, then `called` with the call outcome when the session finishes.
- **Safety:** campaign creation excludes DNC retailers; a suppressed member is skipped at `next`; calls still pass the session DNC gate.
- **Notifications:** in-app feed from the outbox consumer.
- **Compliance / Data quality / Playbooks / Audit:** read-only operational views.

**What "call all in queue" means here:** it creates a browser-dialer campaign and opens the first call. When that call ends, the live console fetches the next queued member and starts the next session automatically. It does **not** silently autodial 97 numbers, because there is no carrier account/number, consent record or campaign pacing yet. A true unattended autodialer is a telephony-campaign feature, not a browser-session feature.

Still missing: campaign scheduling, quiet hours/frequency caps, agent assignment, retry rules, disposition codes, campaign analytics, A/B templates and external notification delivery.

## 6.1 Streaming TTS status

- Sarvam Bulbul WebSocket is implemented with `linear16` at 16 kHz.
- The browser plays PCM through `AudioContext`, scheduling chunks back-to-back.
- Barge-in closes the TTS socket and clears scheduled sources.
- Measured 2026-12-10: TTS first chunk 238–259 ms, turn-to-first-audio 557–965 ms.
- If the WebSocket fails, the runner falls back to the REST WAV path.
- STT remains REST with auto-detect; streaming STT is the next latency step.

## 6.2 Callback scheduling and busy-line promise

- A callback request is parsed into `due_at` from phrases such as “in 2 minutes”, “5 pm”, “17:00”, “after 1 hour” or “tomorrow 10 am”.
- The scheduler marks due callbacks and emits a `callback.due` notification.
- The callback inbox shows due state, attempts and assigned agent, and offers **Call now**.
- Claiming assigns the least-loaded active agent if one is available.
- Starting a browser call with `callback_id` attaches the call session; finishing marks the callback completed.
- If every agent is full (or the retailer already has an active call), the Twilio webhook creates a priority callback in about two minutes and says: “All agents are busy right now. We have scheduled a callback for you in about two minutes.”
- This is not unattended outbound dialing: the due callback is queued and visible; the operator can start a browser call or use the consent-gated Twilio outbound panel/API.

## 6.3 DID/provider status

See `docs/architecture/telephony-provider.md`.

- Numbers are rows, not code: Operations → Telephony links an owned DID to an agent name and language.
- Twilio voice webhook resolves `To` to the registered number and `From` to the caller by ANI.
- The response is TwiML `<Connect><Stream>` with a short-lived signed media token.
- The media adapter converts Twilio μ-law 8 kHz to PCM16 16 kHz for the existing VAD/STT/TTS/tool pipeline, and converts replies back to μ-law.
- DNC, one-active-call and capacity checks still run before the bridge opens.
- Outbound frames are paced at Twilio's 20 ms cadence; barge-in drains queued frames and sends `clear` immediately.
- `call_sessions.provider_call_sid` records the carrier CallSid; the status callback closes terminal calls (`completed`, `busy`, `failed`, `no-answer`, `canceled`).
- `GET /telephony/readiness` and the admin **Live wiring readiness** card check the token, signature validation, HTTPS webhooks, WSS bridge, active DID and agent pool.
- A local smoke test exercised webhook → TwiML → media WebSocket → TTS → μ-law and completed the session. No Twilio account, public tunnel or DID is configured here, so a live PSTN call is still pending.
- Plivo/Exotel have the registry; their media adapters are next.
- **Agent pool:** a number can be mapped to one agent; unmapped numbers route to the least-active active agent. Each agent has a max-concurrent ceiling. A full pool returns a busy TwiML message; calls never share a runner.
- **Concurrency:** the organisation cap defaults to 100 and is atomic through the PostgreSQL advisory lock. The 100-call ceiling is an admission limit, not a load-tested guarantee; provider concurrency and worker count are external constraints.

## 6.4 Dashboard design

The admin shell is now monochrome: near-black page, neutral cards, white primary action. Amber, rose and emerald are reserved for open alerts, failures and confirmed states. This keeps the important signals visible instead of drowning them in accent colour.

The shell includes Queue, Campaigns, Telephony, Retailers, Inbound caller, Callbacks, Orders, Playbooks, Compliance, Data quality and Audit.

## 7. Evaluation weighting — current self-assessment

| Parameter | Weight | Current position |
|---|---:|---|
| Working prototype and completeness | 25% | Strong; full order loop, DNC, callbacks, campaigns; no PSTN |
| Conversation quality and naturalness | 20% | Strong Hindi/English; Telugu switch verified; other languages configured |
| Business logic and personalisation | 20% | Strong deterministic tools and history brief; cross-sell logic still simple |
| Technical architecture and integration | 15% | Strong modular backend, audit/outbox, tenant isolation; no OMS |
| Exception handling and reliability | 10% | Barge-in, takeover, callbacks, complaints, stale-session and provider-error paths |
| Commercial thinking and scalability | 10% | Documented 5-lakh roadmap; no load test or cost-per-order model |

## 8. Next priorities

1. **Live-verify all 11 voices with a microphone**, especially Telugu, Tamil and Bengali STT after auto-detect.
2. **Streaming STT** with partials to finish the latency work; TTS streaming is in place.
3. **Connect one real Twilio DID** through the registry and validate the media bridge end to end.
4. **Campaign scheduling and dispositions**: quiet hours, retries, assignment, SLA and analytics.
5. **External notifications** (WhatsApp/Slack/email) and escalation ownership.
6. **Consent flow and SIP warm transfer**; then a consent-gated outbound dialer.
7. **Authoritative business data**: distributor names, GST, live inventory, price effective dates and OMS contract.
