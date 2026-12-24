# Submission Notes, Presenter Script and Q&A

**Deck version:** 2026-12-10 (final submission build)
**Companion documents:**
`docs/presentation/TPM_Architecture_Decision_Review.md` (decisions, NFR matrix, Q&A)
`docs/presentation/SYSTEM_DESIGN_AND_IMPLEMENTATION.md` (HLD, LLD, agent loop, data model, runbook)

---

## 1. Files to submit

| Deliverable | File | Slides |
|---|---|---:|
| Solution presentation | `docs/presentation/MARICO_Solution_Presentation.pdf` | 5 |
| Solution presentation (editable) | `docs/presentation/MARICO_Solution_Presentation.pptx` | 5 |
| Scalability approach | `docs/presentation/MARICO_Scalability_Approach.pdf` | 3 |
| Scalability approach (editable) | `docs/presentation/MARICO_Scalability_Approach.pptx` | 3 |
| Supporting review | `docs/presentation/TPM_Architecture_Decision_Review.md` | — |

Upload the PDFs to Drive with “Anyone with the link can view”, or use the public repository links below. Paste the two deck links and the repository link into the form.

## 2. Ready-to-paste links

The repository is public, so these resolve today:

- Solution presentation (5 slides):
  `https://github.com/chandhu2k3/Marico_voiceagent/blob/main/docs/presentation/MARICO_Solution_Presentation.pdf`
- Scalability approach (3 slides):
  `https://github.com/chandhu2k3/Marico_voiceagent/blob/main/docs/presentation/MARICO_Scalability_Approach.pdf`
- Hosted live browser demo:
  `https://marico-voiceagent.vercel.app`
- GitHub repository:
  `https://github.com/chandhu2k3/Marico_voiceagent`
- Supporting TPM review:
  `https://github.com/chandhu2k3/Marico_voiceagent/blob/main/docs/presentation/TPM_Architecture_Decision_Review.md`

Drive is preferred for reviewer experience; the repository links are the fallback and already work.

## 3. Five-minute solution narrative

**0:00 — Slide 1: business problem and product.**
“General Trade runs on repeated conversations, and human capacity caps coverage, language range and personalisation consistency. We did not build an IVR. We built an AI seller that takes one call from language choice to a structured, confirmed order — and keeps every commercial decision deterministic.”
Name the users: retailer, telecaller, distributor, sales manager. Point at the evidence strip: 94 tests, 6/6 live evals, 54 golden cases, 11 voices. Say the boundaries in the same breath: browser voice, synthetic data, dated inventory, no live OMS. Frame impact as a hypothesis, not a number.

**0:45 — Slide 2: product journey and FRs.**
Walk the seven stages: language → identity → discovery → recommend → order → confirm → record. For each, say what the retailer experiences and what the system enforces.
Then use the priority cards: P0 is the truth loop; P1 is pilot operations; deferred items need a contract, policy or carrier. End on the business-rule bar: sellable packs, billing price, no GST invention, DNC wins, consent before cross-sell, no OMS claim.

**1:40 — Slide 3: HLD, patterns and decisions.**
“Deterministic core, provider adapters, one transactional truth.” Walk the tiers: channel → stateless access → one runner per call → domain core → data tier → provider pools.
Name the patterns that exist: modular monolith, ports and adapters, repository/service layer, explicit state machine, transactional outbox, idempotency key, replay-safe confirmation.
Then the decision table as trade-offs, not slogans: monolith for one transaction; adapters for vendor flexibility; deterministic backend over LLM autonomy; PostgreSQL for ACID; outbox for no lost effects. Say what each costs.

**3:00 — Slide 4: LLD, NFRs and challenges.**
“The design is only credible if the write path holds.” Admission: dedupe CallSid, global DID, DNC/consent, advisory lock, one active call per retailer, org cap. Turn: VAD → STT → LLM/tools → validation → TTS, with barge-in. Commit: order + items + audit + outbox in one transaction. Confirm: summary hash, stale read-back 409, replay safe.
Then the NFR table with the honest limit next to each achievement: 0.56–0.97 s simple, 1.7–3.0 s order/confirmation, strong order consistency, fallbacks, tenant-scoped security, Prometheus metrics, guarded scale.
Finish with the challenges and the trade-offs: correctness over fluency; explicit failure over fake success.

**4:15 — Slide 5: impact, pilot and roadmap.**
The funnel is the measurement model. The five hypotheses — coverage, consistency, replenishment, visibility, cost — are hypotheses until the pilot. Pilot: one distributor, two languages, 5,000 retailers, four weeks, A/B against human calling, pre-registered gates.
Roadmap: now browser voice and order loop; next 90 days live DID, streaming STT, OMS contract, GST/inventory decisions; before production multi-AZ, failover, load test, SSO/KMS, retention.
Close on the ask: “A telephony sandbox and the data contracts — not a national rollout on day one.”

## 4. Three-minute scalability narrative

The scalability deck is the system-design artifact. Everything on it serves the NFR: 500k calls/day, 5k peak, p95 simple turn ≤ 1 s, strong order consistency, tenant isolation, no lost side effects, fail visible.

**Slide 1 — NFR + HLD.**
“The NFR is the brief: 500,000 calls a day. 500,000 × 3 minutes over a 10-hour window is 2,500 concurrent on average, 5,000 at 2× peak, 13.9 starts per second. That is arithmetic, not measured throughput.”
Walk the HLD: browser/PSTN → stateless access tier → one voice runner per call → deterministic domain core (modular monolith) → PostgreSQL primary/replicas/partitions, Redis, worker + outbox → provider pools. Point at the scale-unit table: API, runners and workers scale horizontally; PostgreSQL and providers do not.
“The binding constraint is provider concurrency and cost per minute, not application servers.”

**Slide 2 — LLD.**
“The HLD only works because three synchronous mechanisms are correct.”
Admission: signature + CallSid dedupe → global DID resolve → DNC/consent/quiet hours → atomic advisory lock with one active call per retailer and an organisation cap → session + signed media token → TwiML/WS. Reject before side effects with 409/429.
Session: listening → thinking → speaking → listening; one runner per call; speech during playback cancels TTS, sends stop_audio, flushes playback and answers only the new turn.
Writes: order + items + audit + outbox in one transaction; unique constraints; SKIP LOCKED outbox with retries and stale reclaim; summary hash rejects stale confirmation; partition candidates.
Close with the bottleneck table: DB lock → distributed admission; single primary → replicas + partitions; provider concurrency → pools + quotas; queue starvation → sharded fair queue; session ownership → Redis; long read-backs → streaming STT.

**Slide 3 — decisions + NFR convergence.**
Each decision has a trigger: monolith → extract voice/worker at tier load; outbox → broker at backlog; DB lock → distributed admission at multi-region; DB routing → provider-aware pools at 5k concurrency; single Postgres → replicas/partitions at saturation; snapshot → live feed on contract; single region → multi-AZ, then multi-region on residency.
Then the NFR table: throughput, concurrency, latency, consistency, availability, tenancy — target vs today. “The gap is the roadmap, not a hidden claim.”
Rollout: pilot 5k with a 100-call test → cluster 50k with regional queues → national 500k with multi-region and provider contracts. Gate on provider error budget, queue-wait p95, connect p95, tool success, cost per confirmed order, DNC/complaints.
Ask: telephony sandbox and provider rate/concurrency contracts to run the load test.

## 5. Live demo, if asked

1. Open the console and select **R002** (Modern Kirana Store).
2. Start a browser voice session. The UI states it is not a PSTN call.
3. Answer the language question; confirm the store identity.
4. Ask for Parachute 500 ml × 12 packs. Show stock, draft line and the snapshot warning.
5. Ask for Saffola Gold 5 L × 2. Show the second line and the authoritative read-back.
6. While the read-back is playing, interrupt: “Ruko — sirf 6 pack karo.” Audio stops immediately, the playback queue clears, and the agent responds only to the change; the read-back updates.
7. Confirm explicitly. Show the confirmed order, audit event and notification.
8. Optional surprise paths:
   - “10 box bhej do” → agent asks for sellable packs; no line created.
   - “Mera pichhla order galat aaya tha” → complaint recorded, escalation.
   - “Mujhe dobara call mat karna” → DNC suppression and call end.
9. Show the DNC retailer R001 blocked at session start.
10. If the microphone fails, use typed input — same pipeline, same tools, same evidence.
11. Optional: run `telephony_smoke.py` for the inbound media bridge, and `inbound_concurrency.py --calls 5 --cleanup` for admission.

## 6. Numbers you may use

| Claim | Value | Qualification |
|---|---:|---|
| Backend tests | 94 pass | Re-run 2026-12-10 |
| Live LLM evals | 6/6 | Small behavioural set |
| Golden cases | 54 | 24 automated, 4 partial, 26 manual |
| Voices configured | 11 | Bulbul v3 |
| Voices live-exercised | 4 | Hindi, English mixed, Telugu switch, Gujarati greeting/identity |
| Simple turn latency | 0.56–0.97 s | Local, end of speech to first audio |
| Order line latency | 1.9–2.6 s | Local observation |
| Confirmation latency | 1.7–3.0 s | Local observation |
| TTS first chunk | 0.24–0.26 s | Local observation |
| Snapshot date | 2026-11-20 | Not live stock |
| Capacity maths | 2,500 avg / 5,000 peak / 13.9 per second | Planning assumptions |
| Org admission cap | 100 | Guard, not a load-tested guarantee |
| Per-agent ceiling | 10 | Default; database-counted |
| Agent routing | least-loaded active | Application-level, not an external L7 |

**Never say:** “all 54 golden cases are live LLM evals”; “streaming STT is implemented”; “orders have immutable revisions”; “live OMS”; “live inventory”; “production-ready”; “external L7 load balancer”; “load-tested concurrency”; any percentage uplift or cost saving.

## 7. Q&A

**Is this a real phone call?**
No. The demonstrated channel is a browser audio session with real Sarvam STT, LLM and TTS. Twilio inbound and outbound adapters are implemented and locally smoke-tested; no carrier account, DID or public tunnel exists here. Trial accounts strip `<Stream>`, so a live test needs a paid account. We do not claim a call we have not made.

**Why a monolith?**
Transactional order truth and delivery speed. The voice runner and worker are separate processes; we extract services when load or ownership demands it. We did not start with microservices we could not operate.

**How do you prevent hallucination?**
The LLM cannot set price, pack identity, stock, totals, confirmation or DNC. It requests typed tools; the backend validates. Confirmation binds to a canonical summary hash, a stale read-back is rejected, and critical actions are audited.

**How does load balancing work?**
A DID is a route, not a session. Each call gets its own runner, transcript and order context. A number maps to an agent or the least-loaded active agent in the pool, with a per-agent ceiling (default 10). When the pool is full, the caller gets a busy message and a priority callback. Organisation admission is atomic, so two workers cannot both take the last slot. This is database-backed application-level routing, not an external L7 balancer, and it is not load-tested at carrier level.

**What happens when the retailer interrupts?**
Speech during playback cancels the TTS stream, sends `stop_audio`, flushes the browser queue and discards late audio. The new utterance becomes the next turn, so the agent answers the interruption rather than finishing the old sentence. Typed input during playback does the same. Covered by dedicated tests. The remaining limit is microphone echo tuning and the fact that takeover is not a SIP transfer.

**Is the order revisioned?**
Hash-bound confirmation is implemented. The immutable revision ledger and transcript-turn binding are accepted design (ADR 0003), not current schema. I will not overclaim them. Today's guarantee: confirmation must match the latest summary hash; replay returns the same confirmed order without a duplicate event.

**How do you reach 5 lakh/day?**
2,500 concurrent average, 5,000 peak, 13.9 starts per second. A campaign scheduler, sharded durable queue, stateless runners with session ownership, provider pools, backpressure, DLQ, partitions and per-tenant quotas. The binding constraint is provider concurrency and cost per minute.

**What does it cost?**
Cost per confirmed order is one gate metric, not the pitch. It is telephony + STT + LLM + TTS + infrastructure + human exception, divided by confirmed orders. No saving is quoted before the pilot, because vendor rates and the human baseline are not contracted yet.

**What about languages?**
Eleven voices configured; four live-exercised. The agent asks language first, switches explicitly, and stays stable after confirmation. Seven voices still need microphone verification; we do not promise them.

**What happens when a provider fails?**
TTS→REST, mic→typed, empty STT→listen, provider error→honest message plus callback/escalation, DNC fails closed, outbox retries and reclaims. No tested alternate-provider failover or multi-region availability yet.

**Is stock live?**
No. It is the 2026-11-20 snapshot, labelled. We validate against the mapped distributor line and reject oversell. Live stock and reservation need a distributor contract and freshness SLA.

**Why no GST?**
No authoritative rate or inclusive/exclusive basis. Orders carry `tax_status="unresolved"` and no tax amount. We will not invent a commercial fact.

**How do you prove business impact?**
We do not assert it. The prototype emits the funnel events and cost inputs. The pilot is a four-week A/B against human calling with pre-registered gates. Any uplift is a hypothesis until measured.

**What is missing before production?**
Live carrier/DID and consent policy, streaming STT, OMS contract, GST and inventory decisions, distributor registry, immutable revision ledger, SIP transfer, external notifications, multi-AZ/HA, SSO/KMS, retention policy, and a real load test.

**What would you do in 30 days?**
Run the pilot loop with one distributor and two languages; connect one live DID with consent and quiet hours; measure p95 and cost per confirmed order; sign the OMS and inventory contracts; decide GST and distributor identity.

## 8. Delivery checklist

- [ ] Solution PDF/PPTX uploaded or linked (5 slides).
- [ ] Scalability PDF/PPTX uploaded or linked (3 slides).
- [ ] GitHub repository link pasted and public.
- [ ] `.env` and secrets not committed.
- [ ] `pytest -q` → 94 passed.
- [ ] Both PDFs open without overflow; notes present in PPTX.
- [ ] Supporting TPM review linked (optional but recommended).
- [ ] Say the boundaries out loud: browser, synthetic data, dated snapshot, no GST, no live OMS, no PSTN claim.

## 9. Regenerating the decks

```powershell
cd C:\Users\bunny\DEV\resume_projects\Marico_voiceagent
backend\.venv\Scripts\python.exe docs\presentation\build_submission_decks.py
```

Then export both PPTX files to PDF with PowerPoint (File → Export → PDF), or run the COM export used during the build. Preview images regenerate from the PDFs into `docs/presentation/preview/`.
