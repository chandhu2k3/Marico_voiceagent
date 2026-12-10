# Senior Engineering Review — 2026-12-10

- **Scope:** backend, frontend, data model, voice pipeline, telephony, tests, operations.
- **Evidence:** code inspection, 94 passing backend tests, 59% statement coverage, CI workflow, live local DB, local Twilio media-bridge smoke.
- **Verdict:** a strong, demonstrable prototype with unusually good domain discipline. It is **not production-ready**, and a few real telephony/concurrency bugs should be fixed before claiming a live carrier call.

## 0. Completion update — 2026-12-10

Implemented after this review:

- P0: idempotent Twilio webhook by CallSid, global DID ownership, callback scheduler `SKIP LOCKED`, DNC cancels queued callbacks.
- P1: admin `allSettled` loading, short-lived WebSocket ticket, rate limiting, no-input/max-call timers, Prometheus metrics, separate worker entrypoint, consent-gated Twilio outbound Calls API with allowlisted self-test, quiet hours and busy/no-answer retry scheduling.
- P2: backend coverage reporting (59%), API load-test script, callback reschedule and outbound-attempt history APIs.

Still blocked or pending: live carrier account/number, unattended outbound auto-dial, frontend browser E2E (Playwright browser download hit the machine's disk limit), SIP transfer, external notification channels, OMS/GST/distributor/live-inventory data contracts. The review below remains the detailed baseline.


---

## 1. Maturity scorecard

| Area | Rating | Why |
|---|---:|---|
| Domain and business logic | 4.5 / 5 | Deterministic stock, pack, price, confirmation, DNC and audit rules; no invented GST/stock/names |
| Working prototype | 4.5 / 5 | End-to-end browser voice, tools, order, callbacks, campaigns, admin |
| Voice UX | 3.5 / 5 | Streaming TTS and barge-in work; STT is REST, seven voices unverified, no idle-call handling |
| Architecture | 4 / 5 | Clean modular monolith, tenant scoping, outbox, provider adapters; some very large modules |
| Reliability | 3 / 5 | Good guards, but webhook idempotency, scheduler locking and multi-worker behavior need work |
| Security | 3 / 5 | JWT/RBAC/signatures good; query-string tokens, no rate limiting, demo credentials |
| Testing | 4 / 5 | 94 backend tests, 59% coverage report and CI; API load script added; no frontend tests and no coverage gate yet |
| Telephony | 3 / 5 | Inbound code and local bridge verified; no live carrier call, no outbound, no SIP transfer |
| Operations and scale | 2.5 / 5 | In-process schedulers, no metrics/tracing, no production Dockerfiles, no worker topology |
| Documentation | 4.5 / 5 | Excellent traceability, runbooks and honest limitations |

---

## 2. What is genuinely solid

- **Business invariants live outside the LLM.** Price, pack identity, stock ceiling, confirmation hash and DNC are deterministic services, not prompt suggestions.
- **Tenant isolation** comes from the authenticated principal, not request data. Every business table is organisation-scoped.
- **Audit, idempotency and outbox** are real: workbook SHA, replay-safe confirmation, one notification per event.
- **The order lifecycle is defensible:** draft → absolute pack lines → stock check → read-back → summary hash → confirmed order; stale read-back is rejected.
- **Voice pipeline** is provider-abstracted, streaming TTS is measured, barge-in clears playback, and the Twilio media adapter is isolated.
- **CI is meaningful:** lint, format, mypy, tests, Alembic check, OpenAPI contract diff, frontend typecheck and build.
- **Docs are candid.** The project does not claim PSTN, live stock, GST or production scale it does not have.

---

## 3. P0/P1 issues found in the code

### 3.1 Twilio inbound webhook is not idempotent by CallSid

`twilio_voice` always calls `prepare_inbound_telephony_call`, which always creates a new `CallSession`. If Twilio retries the webhook (timeout, proxy hiccup), the retry hits the one-active-call-per-retailer guard and returns the **busy callback promise** for a call that is already connected.

**Fix:** look up the existing session by `provider_call_sid` first; if active, mint a fresh media token and return the same TwiML. Add a unique index on `provider_call_sid` and an integration test with a repeated `CallSid`.

### 3.2 DID uniqueness is per organisation, but the webhook lookup is global

`telephony_numbers` is unique on `(organization_id, phone_e164)`. `find_telephony_number` looks up by `(provider, phone_e164)` across all organisations. Two tenants could register the same DID, and the public webhook would route to whichever row the database returns first.

**Fix:** make `(provider, phone_e164)` globally unique, or reject a duplicate at registration with a clear error. Add a test.

### 3.3 Callback scheduler is not safe with more than one worker

`mark_due_callbacks` selects open due callbacks and updates them without `FOR UPDATE SKIP LOCKED`. Every API process runs the scheduler, so two workers can mark the same callback due and emit duplicate notifications.

**Fix:** select with `with_for_update(skip_locked=True, of=Callback)`, or move the scheduler to a single worker/leader. Add a concurrency test.

### 3.4 DNC applied after scheduling does not cancel the callback

Suppression is checked at callback creation, claim and attach, but `add_suppression` does not cancel an already-open/due callback. The scheduler will still mark it due and notify the team, and only the claim will fail.

**Fix:** in `add_suppression`, cancel open/due callbacks for that retailer, mark campaign members skipped where appropriate, emit an audit event and a notification. Add a test.

### 3.5 WebSocket access token is in the query string

The browser voice socket uses the access JWT in `?token=`. Query strings are commonly logged by proxies, gateways and browser history. The Twilio media token is also in the TwiML URL, but it is short-lived and call-scoped; the user access token is not.

**Fix:** add a short-lived realtime ticket endpoint (60 seconds, single session), use that in the WebSocket URL, and redact tokens from logs. Keep the media token short-lived.

### 3.6 Admin load is all-or-nothing

`loadAll` uses `Promise.all` across dashboard, retailers, orders, callbacks, notifications, campaigns, telephony numbers, agents and readiness. One failing endpoint (for example, an older backend without `/telephony/readiness`) blanks the whole admin console.

**Fix:** `Promise.allSettled` with per-panel error states, or load readiness separately. Add a UI test for a failed endpoint.

### 3.7 No rate limiting or brute-force protection

Login, webhook, REST and WebSocket endpoints have no application-level rate limit. Twilio signature validation helps the voice webhook, but auth and general API abuse are unprotected.

**Fix:** rate limit at the reverse proxy and/or Redis; add login attempt throttling and a per-organisation request budget. Add tests for 429 behavior.

### 3.8 Background work is in the API process

The outbox consumer and callback scheduler start inside the FastAPI process. The outbox uses `SKIP LOCKED`, but the callback scheduler does not, and running N API workers multiplies schedulers.

**Fix:** run background workers as a separate process/container with a leader lock, or make every loop `SKIP LOCKED` and idempotent. Document the worker topology.

### 3.9 No idle-call or max-duration handling

The VAD finalizes utterances, but there is no “no input” prompt, no silence timeout and no maximum call duration in the runner. A silent PSTN call can stay open indefinitely.

**Fix:** add a configurable no-input timeout with one re-prompt and hangup, plus a max call duration; send Twilio `<Hangup>`/close cleanly. Test with a silent media stream.

### 3.10 No observability beyond logs

There are per-turn metrics in the database and structured logs, but no `/metrics`, tracing, error budget or alerting. A production pilot cannot see p95 latency, tool failure rate, provider errors or stuck calls.

**Fix:** Prometheus/OpenTelemetry, RED metrics, provider error counters, stuck-session gauge, alerts for callback backlog and webhook 5xx.

---

## 4. What is missing as a product

| Gap | Impact | Priority |
|---|---|---|
| Outbound Calls API adapter | Cannot place real callbacks/campaign calls | P1 if both directions |
| Consent model per retailer number | Outbound would be non-compliant/unsafe | P0 before outbound |
| Quiet hours, frequency caps, retry/no-answer policy | Outbound can annoy retailers or get blocked | P1 |
| Callback reschedule UI and attempt history | Operators cannot manage failed callbacks | P1 |
| External notifications (WhatsApp/Slack/email) | Due callbacks only exist in the dashboard | P2 |
| SIP warm transfer / human bridge | Takeover is a browser pause only | P2 |
| OMS contract and acknowledgement | Order record stops at our DB | P1 for production |
| GST, distributor legal names, live inventory, price effective dates | Business data decisions, not code | External |
| Order cancellation/returns/partial fulfilment | Real trade lifecycle beyond capture | P2 |
| Recommendation ranking/cross-sell acceptance model | Cross-sell is prompt-driven, not measured | P2 |
| Campaign scheduling/dispositions/analytics | Browser queue is manual | P2 |
| Load test at 100 concurrent calls | Admission cap is not a provider guarantee | P2 for assignment, P1 for production |

---

## 5. Code quality and maintainability

- `backend/app/modules/sales/service.py` is ~2,960 lines. Split by capability: retailers, catalogue, orders, callbacks, campaigns, telephony routing, inbound resolution.
- `frontend/src/features/admin/admin-console.tsx` is ~2,900 lines; `live-console.tsx` is ~1,390. Extract tabs/panels and hooks; add component tests.
- `audioop` is deprecated and removed in Python 3.13. The project pins `<3.13`, which is fine now but blocks the upgrade. Replace with a small μ-law/rate module or `audioop-lts`.
- `provider_call_sid` has a non-unique index. Make it unique per provider and add a migration.
- Add indexes for `call_sessions (organization_id, status, started_at)` and `callbacks (organization_id, status, priority, due_at)` for capacity and due scans at scale.
- Add `make`/task scripts for the common commands; the README is good but multi-step.

---

## 6. Testing gaps

- No frontend unit/component/E2E tests. Add Playwright for login → retailer → call start (mocked socket) → order panel → admin tabs.
- No coverage gate. Add `pytest-cov` and a conservative threshold.
- No Twilio webhook retry/idempotency test, no callback scheduler concurrency test, no DNC-after-schedule test.
- No load test. Use k6/Locust against a mock voice provider for 100 concurrent WebSocket sessions; separately validate real provider limits.
- No chaos/failure tests for Sarvam timeouts, TTS socket drop, database restart, Redis loss.
- Golden set is 54 cases, but many live-voice cases remain manual. Automate the deterministic tool paths.

---

## 7. Security and compliance review

- Query-string access token: fix.
- No rate limiting / login throttling: fix.
- Demo password prefilled on login: acceptable for a local demo, not production; gate by environment.
- Twilio signature validation is optional and defaults off; production must require it.
- No consent record for outbound; required before any retailer call.
- No recording, which is good for the prototype, but a production recording/consent policy is still needed.
- Audit retention and PII retention policy are not defined.
- CORS is localhost-only by default; production origins must be explicit.
- Secrets are server-side; no secret is sent to the browser. Good.

---

## 8. Recommended sequence

### Next 1–2 days (correctness before any live carrier call)

1. Idempotent inbound webhook by `provider_call_sid`.
2. Global DID uniqueness (or duplicate rejection).
3. Callback scheduler `SKIP LOCKED` and DNC auto-cancel.
4. Admin `allSettled` loading.
5. Add tests for all four.

### Next 3–5 days (operational hardening)

6. Realtime ticket for WebSocket auth; remove access JWT from query.
7. Rate limiting and login throttling.
8. No-input/re-prompt and max call duration.
9. Metrics endpoint and stuck-call/backlog alerts.
10. Separate worker process for scheduler/outbox.

### Next 1–2 weeks (if pursuing outbound)

11. Consent table and outbound gates.
12. Twilio Calls API adapter and self-test to an allowlisted phone.
13. Callback auto-dial with retry/no-answer policy.
14. Callback reschedule UI and attempt history.

### Before production

15. OMS contract, GST, distributor registry, live inventory.
16. Frontend tests, load test, deployment hardening.
17. Security review, consent/recording policy, audit retention.
18. SIP warm transfer and external notifications.

---

## 9. Assignment-specific recommendation

The assignment does **not** require a live PSTN number. The browser voice demo is the submitted channel and already covers the functional loop. Do not let Twilio cost or India carrier limits consume the remaining time.

Best use of effort now:

1. Fix the correctness issues that would embarrass a live demo (webhook retry, DNC callback, admin load).
2. Make the demo crisp: two consecutive campaign calls, callback due → Call now, DNC block, surprise scenarios.
3. Keep the telephony story honest: inbound bridge implemented and locally smoke-tested; live carrier call pending account/number.
4. If budget allows after that, buy one US number and run the self-test; treat it as a bonus, not a blocker.

The project is in good shape. The remaining work is mostly hardening and honesty, not a rewrite.
