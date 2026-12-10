# MARICO — Intelligent Sales OS
## Presentation outline, demo script and business narrative

- **Format:** 12 slides / ~8–10 minutes + 6–8 minute live demo
- **Audience:** Marico AI Sales Transformation Taskforce
- **Status:** Working prototype, synthetic data, browser voice session (not PSTN)

---

## Slide 1 — Title

**MARICO — Intelligent Sales OS**
An AI sales representative for General Trade that can listen, recommend, validate stock, capture an order and confirm it.

Tagline: **“Don’t just tell us how AI can transform a business. Show what can be built.”**

---

## Slide 2 — The business problem

General Trade runs on repeated retailer conversations:

- Telecallers can reach only a limited number of retailers per day.
- Retailers are not always available when called.
- Conversations are transactional; personalisation and cross-sell are inconsistent.
- Language and regional preference make standard scripts ineffective.
- Replenishment, stock and order context live in different places.

The opportunity is not an IVR. It is a scalable, personalised sales channel that respects the retailer’s time and the distributor’s stock reality.

---

## Slide 3 — What we built

A working end-to-end prototype:

1. Retailer console with 100 synthetic retailers and DNC status.
2. Live browser voice conversation in Hindi/English.
3. Personalisation from 1,000 historical purchase rows.
4. Verified catalogue, pack identity and distributor snapshot stock.
5. Cross-sell with retailer consent.
6. Draft order with pack-level quantities and billing prices.
7. Exact read-back and explicit confirmation.
8. Structured order record, audit trail and outbox event.
9. Callback, complaint, DNC and escalation handling.

Deliberately not claimed: PSTN call, live inventory, GST calculation, production OMS.

---

## Slide 4 — Live demo flow

**Retailer:** R002 — Modern Kirana Store, Lucknow, Hindi, distributor D001, 10 purchase rows, 20 stock lines, DNC clear.

1. Operator starts a **live browser voice session**. The UI says it is not a PSTN call.
2. Riya greets the retailer and confirms identity.
3. Retailer says stock is low and asks for Parachute Coconut Oil 500 ml × 12 packs.
4. Backend resolves P001, checks 134 packs in the 2026-11-20 snapshot, writes the draft line.
5. Riya suggests Saffola Gold 5 litre; retailer adds × 2. Backend checks 7 packs.
6. Riya reads back the exact order: 14 packs, ₹3,752 subtotal, GST unresolved.
7. Retailer says “Haan, order confirm kar dijiye.” Backend confirms with the latest summary hash.
8. Order panel shows the confirmed order number; dashboard value updates.

Fallback: if mic permission is unavailable, the scenario chips use the same agent pipeline.

---

## Slide 5 — Conversation quality

What makes it feel like a salesperson, not an IVR:

- Short, natural turns; one question at a time.
- Retailer’s language, including code-switching.
- Purchase-history personalisation after identity verification.
- One relevant cross-sell suggestion, with permission.
- Barge-in support; the retailer can interrupt.
- Honest handling of missing stock or unsupported questions.
- No product, price, stock or tax is invented.

Measured with streaming TTS on 2026-12-10: STT 0.5–1.0 s; LLM+tools 0.3–1.1 s; TTS first audio chunk 0.24–0.26 s; end of speech to first audio 0.56–0.97 s on simple turns. Confirmation and long read-backs remain ~1.7–3.0 s. Streaming STT is the next latency step.

---

## Slide 6 — Architecture

```text
Browser (mic + typed fallback)
  │ WebSocket: PCM16 16 kHz, transcripts, tool events, WAV audio
  ▼
FastAPI voice session
  ├── VAD + pre-roll + barge-in
  ├── Sarvam Saaras STT
  ├── Sarvam-105B chat + typed tools
  ├── deterministic domain services
  │     retailer · catalogue · stock · order · DNC · audit
  └── Sarvam Bulbul TTS
        │
        ▼
PostgreSQL: tenant-scoped master data, snapshots, orders, call sessions, audit, outbox
```

- Modular monolith; no premature microservices.
- Provider adapters for voice, telephony and OMS.
- Tenant isolation from authenticated context.
- Business truth is deterministic; the LLM only interprets and chooses tools.

---

## Slide 7 — Business logic

**When to call:** operator-selected retailer, DNC clear, mapped distributor, approved synthetic demo context.

**What to recommend:** purchase history + preference brands + current snapshot stock. The agent asks before cross-selling.

**How much:** pack counts from the retailer; no box/case conversion; stock validation against the mapped distributor line.

**When to escalate:** complaint, unsupported question, provider failure, retailer request, DNC request.

**When to confirm:** only after reading back the latest authoritative order and hearing an explicit yes. The confirmation binds to a summary hash; any later change requires a new draft.

**What never happens:** invented distributor names, phone numbers, GST, pack conversions, live stock, or order success without a backend result.

---

## Slide 8 — Data and personalisation

Workbook facts (synthetic):

- 100 retailers, 10 distributor codes, 10 retailers per distributor.
- 20 SKUs, 14 distinct products, 5 brands, 13 pack labels.
- 1,000 purchase-history rows, 10 per retailer.
- 200 inventory lines, one 2026-11-20 snapshot; 3 DNC retailers.
- 19 call scenarios, including quantity ambiguity, stock-out, language switch, complaint, DNC and wrong-retailer cases.

Design choices:

- Products separate from sellable packs.
- Pack count semantics; 5-litre pack = 1 pack.
- Immutable inventory snapshots; never live availability.
- Retailer-level suppression separate from the raw preference flag.
- No distributor names available → explicit “pending authoritative source”, not a fake name.

---

## Slide 9 — Exception handling and trust

| Situation | Behaviour |
|---|---|
| Retailer is DNC | Session rejected; removal needs an authorised, audited action |
| Out of stock | Structured error; agent offers an alternative or callback |
| Ambiguous pack | Candidate list; agent asks, never guesses |
| Identity unverified | Purchase history refused |
| Complaint | Recorded, escalated, human follow-up |
| Provider failure | Honest error message; callback path |
| Retailer changes quantity | Absolute pack count replaces the line; confirmation invalidated until re-read |
| Retailer says “10 boxes” | No conversion; agent asks for sellable packs |
| Unsupported question | Escalation to a human |

Every critical action is auditable: draft creation, confirmation, suppression create/remove, callback, complaint, call start.

---

## Slide 10 — Business impact

Do **not** invent improvement percentages. The prototype establishes the measurement system:

| Metric | How the prototype enables it |
|---|---|
| Contact rate | Call sessions, outcomes, talk time |
| Successful conversation rate | Dispositions and transcript evidence |
| Order conversion | Drafts vs confirmed orders |
| Average order value | Confirmed subtotal (GST unresolved) |
| Assortment penetration | Distinct SKUs per order vs history |
| Cross-sell acceptance | Suggestion → added line |
| Replenishment frequency | Purchase history vs new order |
| Cost per successful order | STT/LLM/TTS tokens + telephony minutes |
| Escalation rate | Callback/complaint/human events |
| Failed order rate | Tool errors, stock-outs, confirmation failures |
| Repeat ordering | Retailer-level order history |

Commercial hypothesis to test: consistent coverage, faster replenishment and better assortment without claiming results before measurement.

---

## Slide 11 — Scale to 5 lakh outlets/day

Current prototype is single-session and local. A credible production path:

1. **Campaign scheduler** with per-tenant quotas and calling windows.
2. **Queue-based dispatch** (Redis/SQS) with idempotent call attempts.
3. **Concurrency control** per telephony and voice provider; backoff and circuit breakers.
4. **Stateless voice runners** with Redis session ownership; horizontal scaling.
5. **Provider capacity planning**: STT/TTS/LLM rate limits, streaming, batching, caching.
6. **Data tiering**: partition calls/transcripts, read replicas for context, immutable snapshots.
7. **Cost controls**: per-minute budget, model routing, short turns, fallback voices.
8. **Compliance**: DNC recheck immediately before dial, consent, recording policy, regional data residency.
9. **Observability**: p50/p95 latency, connect rate, tool failure rate, provider error budgets.
10. **Failure recovery**: callback queues, replay-safe order confirmation, outbox consumers.

At 5 lakh calls/day, the constraint is provider concurrency and cost per minute, not the database alone. The architecture separates those concerns.

---

## Slide 12 — Roadmap and ask

**Now:** working browser voice demo, verified data and order workflow.

**Next 2–4 weeks:**
- Streaming STT for faster end-of-turn capture (streaming TTS is already live).
- Authoritative distributor name registry.
- Real telephony sandbox with consent and DNC recheck.
- Shelf-stock capture and persistence.
- GST strategy configuration and tax boundary implementation.

**Before production:**
- India telephony/KYC and recording policy.
- OMS contract and acknowledgement.
- Security review: short-lived realtime tickets, secrets, rate limits.
- Evaluation set from the 19 scenarios + live surprise scenarios.

**Ask:** approve a telephony sandbox and the business decisions on distributor names, GST and inventory freshness.

---

## Live demo script

### Setup

- Backend running with `VOICE_ADAPTER=sarvam`, `LLM_ADAPTER=sarvam`.
- Frontend at `http://localhost:3000`.
- Select **R002 Modern Kirana Store**.
- Have headphones ready; browser echo cancellation is on.

### Script

1. “This is a live browser audio session, not a phone call. Telephony and recording are disabled.”
2. Click **Start voice call**. Let the Hindi greeting play.
3. Say: “Haan, main Modern Kirana Store se bol raha hoon. Do minute hai.”
4. Say: “Parachute Coconut Oil 500 ml ke 12 pack chahiye, order mein daal do.”
   - Point at the order panel: P001, 12 packs, ₹176, ₹2,112.
   - Point at the stock warning: 2026-11-20 snapshot, not live.
5. Say: “Saffola Gold 5 litre ke 2 pack bhi add kar do.”
   - Order: 2 lines, 14 packs, ₹3,752.
6. Say: “Haan, order confirm kar dijiye.”
   - Confirmed order number, confirmation text, audit/outbox.
7. Optional surprise scenarios:
   - “Aapka Saffola Gold 1 litre ka price kya hai?” → catalogue price, no invention.
   - “10 box bhej do” → agent asks for sellable packs.
   - “Mera pichhla order galat aaya tha” → complaint recorded + escalation.
   - “Mujhe dobara call mat karna” → DNC suppression + end.
8. Show the DNC retailer R001: Start is blocked with the policy message.
9. Show latency cards: per-turn STT/LLM/TTS and end-of-speech to first audio.

### If the microphone fails

Use the scenario chips in order: identity → Parachute → Saffola → confirm. The same tools, order state and audit trail are used.

### What to say honestly

- “Browser voice, not PSTN.”
- “Synthetic data.”
- “Inventory is a dated snapshot, not live.”
- “GST is unresolved and not calculated.”
- “Distributor names are missing from the source; we do not invent them.”
- “Measured latency is 0.6–1.0 s on simple turns with streaming TTS; confirmation read-backs are 2–3 seconds.”

---

## Business impact framing (no invented numbers)

Use the prototype to measure, not to assert:

- Baseline: manual calling coverage, connect rate, order conversion, AOV, assortment.
- Prototype: per-call latency, tool success, stock-out rate, confirmation rate, escalation rate.
- Pilot design: A/B a cohort of retailers with human review, same dataset and calling windows.
- Decision metrics: cost per confirmed order, incremental assortment, repeat rate, complaint rate.
- Guardrails: DNC complaints, wrong-retailer rate, hallucination audits, order cancellation rate.

Only claim results that are measured in the pilot.
