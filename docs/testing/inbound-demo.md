# Demonstrating Inbound, Concurrency and Queues Without a Carrier

You do **not** need a live Twilio number to demonstrate the inbound path. There are three layers.

## 1. Inbound audio bridge (local)

`backend/scripts/telephony_smoke.py` posts a real Twilio-shaped voice webhook, follows the TwiML media token, opens the media WebSocket and verifies that greeting audio comes back as μ-law frames.

```powershell
# Backend must run with a local bridge URL, e.g.
$env:TELEPHONY_PUBLIC_WSS_URL = "ws://127.0.0.1:8000"

backend\.venv\Scripts\python.exe backend\scripts\telephony_smoke.py `
  --ws-base ws://127.0.0.1:8000
```

Expected: `PASS`, media frames, session `completed`. This proves the webhook, signed media token, μ-law adapter, greeting TTS and session close.

## 2. Inbound admission and concurrency

`backend/scripts/inbound_concurrency.py` posts N real webhook requests with unique callers and CallSids. It does **not** open media streams, so it spends no STT/TTS. It shows:

- accepted vs rejected calls;
- active inbound sessions;
- agent assignment state;
- the busy/capacity path when the pool or organisation cap is full.

```powershell
backend\.venv\Scripts\python.exe backend\scripts\inbound_concurrency.py `
  --base http://127.0.0.1:8000 --calls 5 --cleanup
```

Observed local run:

```text
calls=5 accepted=5 rejected=0
active=5 inbound=5 outbound=0 unassigned=5
cleaned=5 test sessions
```

Use a **test database** for a 100-call run. The harness creates one provisional retailer per synthetic caller, so do not run it against a shared demo database without cleanup.

The admission cap is a database limit, not a provider guarantee. Twilio and Sarvam concurrency, worker count and real media streams still need a carrier load test.

## 3. Queue categories and drafts

The same database exposes the operational categories without a phone call:

| Category | Where | Status values |
|---|---|---|
| Callable retailer queue | Admin → Queue | callable, DNC suppressed, provisional |
| Campaign queue | Admin → Campaigns | queued, calling, called, skipped |
| Callback queue | Admin → Callbacks | open, due, in_progress, completed, failed, canceled |
| Inbound identity | Admin → Inbound / Retailers | matched, provisional, needs review |
| Orders | Live console and Admin → Orders | draft, confirmed |
| Outbound attempts | Callback attempt history API / admin logs | queued, dialing, answered, busy, no_answer, failed |

**Drafts:** a voice call creates an `Order` with `status=draft`; the live console's order panel shows lines, stock and subtotal before confirmation. `confirm_order` changes it to `confirmed`. Admin → Orders lists both, so you can demonstrate a draft that was never confirmed, and a confirmed order with audit/outbox evidence.

## Demo script without a number

1. Start the backend and frontend.
2. Run `telephony_smoke.py` — inbound audio bridge.
3. Run `inbound_concurrency.py --calls 5 --cleanup` — admission and session creation.
4. Open Admin → Queue and point out callable vs DNC vs provisional.
5. Open Admin → Campaigns and show queued/calling/called/skipped.
6. Open Admin → Callbacks and show open/due/in_progress/failed/canceled.
7. Start a browser call, add a line but do **not** confirm — show the draft in the order panel and Admin → Orders.
8. Confirm the order — show status change, audit and notification.
9. Explain honestly: the media bridge and admission path are local; a live carrier call is pending the paid Twilio number and tunnel.

## What is still not demonstrated

- a real PSTN carrier leg;
- real 100 concurrent media streams (only admission and session creation);
- provider-side concurrency limits and per-minute cost;
- a live operator takeover bridge (browser pause only).

Those are external or provider-dependent, not missing queue logic.
