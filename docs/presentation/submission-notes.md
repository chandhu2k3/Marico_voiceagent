# Submission Notes and Presenter Script

## Files to upload

| Deliverable | File | Slides |
|---|---|---|
| Solution presentation | `docs/presentation/MARICO_Solution_Presentation.pdf` | 5 |
| Solution presentation (editable) | `docs/presentation/MARICO_Solution_Presentation.pptx` | 5 |
| Scalability approach | `docs/presentation/MARICO_Scalability_Approach.pdf` | 3 |
| Scalability approach (editable) | `docs/presentation/MARICO_Scalability_Approach.pptx` | 3 |

Upload the PDFs (or PPTX) to a Drive folder, set sharing to “Anyone with the link can view”, then paste the two links into the form. Use the GitHub repository URL for the third field.

## Ready-to-paste links (public repository, no upload needed)

The repository is public, so these work as submission links today:

- Solution presentation (5 slides):
  `https://github.com/chandhu2k3/Marico_voiceagent/blob/main/docs/presentation/MARICO_Solution_Presentation.pdf`
- Scalability approach (3 slides):
  `https://github.com/chandhu2k3/Marico_voiceagent/blob/main/docs/presentation/MARICO_Scalability_Approach.pdf`
- GitHub repository:
  `https://github.com/chandhu2k3/Marico_voiceagent`

Preferred: upload the two PDFs to Drive so a reviewer sees a file preview without leaving the form; the repository links above are the fallback if Drive is not available before the deadline.

## GitHub repository

The repository already has an `origin` remote:

```text
https://github.com/chandhu2k3/Marico_voiceagent.git
```

Before pushing, confirm no secrets are tracked:

```powershell
git status --short
git check-ignore -v .env backend/.env frontend/.env.local
```

Then commit and push:

```powershell
git add -A
git commit -m "MARICO AI telecalling prototype: voice agent, telephony, operations console, tests and submission decks"
git push origin main
```

The repository must contain the working prototype, tests, migrations, docs and the two decks. Do **not** commit `.env`, API keys or Twilio tokens.

## Five-minute narrative

**0:00 — Thesis.** “This is an AI telecaller that can close an order, not just talk. The hard part is not the demo; it is making price, pack, stock, confirmation and DNC deterministic and auditable.”

**0:30 — Architecture (slide 2).** Walk left to right: browser/Twilio → voice gateway → Sarvam runtime → deterministic domain → Postgres. Point at the black core: “The LLM interprets; the backend decides.” Mention ports and adapters, outbox/idempotency, and the honest PSTN boundary.

**1:30 — Stack and integrations (slide 3).** “Small surface area, explicit contracts.” Sarvam, FastAPI/Next.js, Postgres/Redis, Prometheus. Name the integrations: retailer, pack, history, snapshot stock, order, OMS adapter, DNC, callbacks, DID registry. Say what we deliberately did not invent.

**2:30 — Priorities and tradeoffs (slide 4).** P0 truth loop; P1 pilot operations; deferred data/contracts. Call out the tradeoffs: deterministic vs LLM autonomy, streaming vs REST, browser vs PSTN, snapshot vs live, monolith vs services, consent vs conversion.

**3:30 — Business impact (slide 5).** “Measure the funnel, not the demo.” Coverage, connect, conversation, draft, confirmed, repeat. Show the unit-economics formula, the 4-week pilot, the gates, and the “no invented percentages” rule.

**4:15 — Scalability (3 slides).** “5 lakh calls/day is a queueing and provider-capacity problem.” 500k calls, 10-hour window, 3-minute average = 2,500 concurrent average, 5,000 peak. Then language/distributor edges and the phased rollout.

**5:00 — Ask.** “A telephony sandbox, distributor data contracts, and decisions on GST, live inventory and distributor identity.”

## Q&A answers

**Is this a real phone call?**
“Browser voice today. The Twilio inbound bridge, media adapter and outbound Calls adapter are implemented and locally smoke-tested; a live carrier account/DID is not configured. Twilio’s trial blocks the `<Stream>` verb, so the live carrier test needs an upgraded account. We do not claim a PSTN call we have not made.”

**Why a monolith?**
“Transactional order truth and delivery speed. The voice runner is isolated behind a provider adapter; we extract it when concurrency demands it. We did not start with microservices we could not operate.”

**How do you stop hallucination?**
“The LLM cannot set price, pack identity, stock, totals, confirmation or DNC. Those are backend tools. Confirmation binds to a summary hash; every critical action is audited. A stale read-back is rejected.”

**How do you reach 5 lakh/day?**
“Math first: 2,500 concurrent average, 5,000 peak at 3 minutes. Then a campaign scheduler, sharded queue, stateless runners with Redis session ownership, provider pools, backpressure, partitioned data and per-tenant quotas. The constraint is provider concurrency and cost/minute, not the database alone.”

**What about cost?**
“Cost per confirmed order = telephony minutes + STT minutes + LLM tokens + TTS characters + infra + human exception. We model it; we do not quote a saving before the pilot. Short turns, streaming, caching, model routing and provider mix are the levers.”

**What about languages?**
“11 Bulbul voices configured; Hindi, English, Gujarati and Telugu live-verified. The agent asks the language first, switches explicitly, and stays stable after confirmation. Seven voices remain to be live-verified; we do not promise an untested voice.”

**What is missing?**
“Live carrier/DID, unattended outbound auto-dial, streaming STT, OMS contract, GST policy, live inventory, distributor legal names, SIP warm transfer and a 100-call carrier load test. They are listed as deferred, not hidden.”

**Did you invent the business impact?**
“No. We built the measurement system and the pilot design. Improvement percentages wait for measured results.”

## Live demo, if asked

1. Open the live console and select **R002**.
2. Start a voice call. The greeting asks language; answer “Hindi”; confirm the store; show the open discovery question.
3. Ask for Parachute 500 ml × 12; show stock, draft line and read-back. Do not confirm yet: show the draft in the orders view.
4. Confirm; show the order status, audit and notification.
5. Run `telephony_smoke.py` to show the inbound media bridge without a carrier.
6. Run `inbound_concurrency.py --calls 5 --cleanup` to show admission and session creation.
7. Show the queue categories: callable/DNC/provisional, campaigns, callbacks, drafts/confirmed.

## Submission checklist

- [ ] Two PDFs uploaded to Drive, sharing on.
- [ ] Form links pasted for scalability and solution.
- [x] GitHub repo pushed and public — `88a2ec7` on `main`, verified against `origin`.
- [ ] Two PDFs uploaded to Drive, or repository links used instead.
- [ ] `.env` and secrets not committed.
- [ ] `pytest -q` 94 passed, frontend build passed.
- [ ] Deck opens in PowerPoint/PDF without overflow.
- [ ] Speaker notes are in the PPTX.
