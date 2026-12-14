# DNC, Callbacks and Human Escalation — Verification

**Date:** 2026-12-14
**Scope:** live Sarvam-backed agent, browser WebSocket, typed turns, retailer `R003` (Hindi), plus API checks.

## 1. DNC live test

Setup:

1. Created an open callback for `R003` with reason `DNC verification callback`.
2. Started a voice session, chose Hindi, confirmed `Friends Provisions`.
3. Said: “Mujhe dobara call mat karna, DNC laga do”.

Observed:

| Check | Result |
|---|---|
| Agent tool | `mark_do_not_call` → `ok: true` |
| Suppression | `is_suppressed: true`, reason `retailer_request`, source `voice_agent` |
| Existing callback | status changed from `open` to `canceled` |
| Call outcome | `end_call` followed; call closed |
| DNC removal | `POST /sales/retailers/{id}/dnc/remove` returned 200 (test cleanup) |

Code path:

- `mark_do_not_call` calls `sales_service.add_suppression`.
- `add_suppression` writes the suppression row, an audit event and an outbox event.
- It cancels open/due callbacks for that retailer and marks queued campaign members `skipped` with outcome `dnc`.
- A new session for a suppressed retailer is rejected with `409 retailer_suppressed`.
- Removal is a separate permissioned endpoint requiring a substantive reason; it is audited before/after.

Deterministic guard added:

- Explicit phrases (“do not call”, “stop calling”, “dobara call mat”, “DNC laga do”, etc.) force `mark_do_not_call` on the first tool call.
- “Call me later” and “abhi mat karo, baad mein call karna” are **not** treated as DNC; they remain callback requests.

Limitations:

- Suppression does not silently kill an in-progress call; the agent/tool ends it, or the runner closes it.
- DNC removal needs an authorised operator and a reason; the import never reactivates a suppressed retailer.

## 2. Where callbacks appear

| Surface | What it shows |
|---|---|
| Admin → **Callbacks** tab | Retailer, reason, requested-for text, due time, `due` badge, status, **Call now**, **Done** |
| Dashboard KPI | `Callbacks open` count |
| Notifications feed | `callback.due`, `callback.canceled`, complaint/order/suppression events from the outbox |
| Live console | Opens with `?retailer=…&callback=…`; starting the call attaches the callback; finishing completes it |

Backend handling:

- `record_callback` stores reason, requested time, priority, due time.
- `mark_due_callbacks()` runs every 15 seconds, claims due rows with `FOR UPDATE SKIP LOCKED`, and emits notifications.
- Busy line / full agent pool creates a priority callback in about two minutes.
- `claim`, `complete`, `reschedule` and `attempts` APIs exist; the current UI exposes **Call now** and **Done**, not reschedule/attempt-history buttons.
- DNC cancels open/due callbacks and skips queued campaign members.
- No unattended callback dialer: an operator starts the call, or the consent-gated Twilio outbound adapter is invoked explicitly.

## 3. Human escalation

| Trigger | Backend action | Operator surface |
|---|---|---|
| Agent calls `escalate_to_human` | Creates a callback with `reason = human_escalation: …`, outcome `escalated` | Callbacks inbox |
| Retailer complains | Complaint row + audit + notification, outcome `complaint` | Notification feed and audit; no dedicated complaints tab |
| Operator takeover | `takeover active=true`; agent paused, `state=human`, retailer turns ignored | Live console **Take over / Resume agent** |
| Capacity / full pool | Busy message + callback | Callbacks inbox |

Not implemented:

- SIP warm transfer or a live audio bridge to a human.
- Supervisor listen/whisper.
- External paging (WhatsApp/Slack/email).
- Escalation ownership and SLA assignment beyond the prototype callback queue.

The honest contract: the agent records a callback or complaint with a reason, stops pretending it can resolve the issue, and a human picks it up from the Callbacks queue. A true warm transfer is a production gap.
