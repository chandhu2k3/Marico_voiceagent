# Twilio Live Test Runbook

- **Goal:** take one real Twilio DID from zero to a working inbound AI call, then verify order capture and failure paths.
- **Scope:** inbound PSTN and consent-gated operator-initiated outbound. Unattended auto-dial is not enabled.
- **Trial accounts cannot run this bridge:** Twilio strips `<Stream>` on trial accounts. Upgrade first.
- **Before this:** obtain the number with `docs/telephony/twilio-number-setup.md`.
- **Last updated:** 2026-12-10

---

## 1. What you need

| Item | Detail |
|---|---|
| Twilio account | Upgraded/paid account. Trial accounts block the `<Stream>` verb and custom outbound TwiML |
| Twilio credentials | Account SID and Auth Token |
| Twilio number | A voice-capable number in E.164; a US local number is recommended for the test, e.g. `+1XXXXXXXXXX` |
| Public tunnel or deployment | `https://` for webhooks and `wss://` for the media stream |
| Backend running | FastAPI on `127.0.0.1:8000` (or deployed) |
| Sarvam key | `SARVAM_API_KEY` with STT, chat and TTS access |
| A test phone | The phone you will call from |

**Important:** Twilio cannot reach `localhost`. The tunnel/deployment must expose the same backend on both HTTPS and WSS.

---

## 2. Environment

Set these in the backend process before starting it (PowerShell example):

```powershell
$env:SARVAM_API_KEY       = "<sarvam-key>"
$env:VOICE_ADAPTER        = "sarvam"
$env:LLM_ADAPTER          = "sarvam"

$env:TWILIO_ACCOUNT_SID   = "ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
$env:TWILIO_AUTH_TOKEN    = "<twilio-auth-token>"
$env:TWILIO_VALIDATE_SIGNATURE = "true"

# Public host from the tunnel, without the API path
$env:TELEPHONY_PUBLIC_WEBHOOK_URL = "https://<public-host>/api/v1/telephony/twilio/voice"
$env:TELEPHONY_PUBLIC_STATUS_URL  = "https://<public-host>/api/v1/telephony/twilio/status"
$env:TELEPHONY_PUBLIC_WSS_URL     = "wss://<public-host>"

$env:VOICE_STREAMING_TTS   = "true"
$env:VOICE_STT_AUTO_LANGUAGE = "true"
$env:VOICE_MAX_CONCURRENT_CALLS = "100"
$env:VOICE_VAD_THRESHOLD   = "0.022"
```

Then start the backend from `backend/`:

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Notes:

- `TELEPHONY_PUBLIC_WSS_URL` is the host only. The app appends `/api/v1/telephony/twilio/stream?token=...`.
- `TELEPHONY_PUBLIC_WEBHOOK_URL` must exactly match the URL configured in Twilio, including the scheme and host.
- Signature validation is required for a real number. Keep `TWILIO_VALIDATE_SIGNATURE=true`.
- Restart the backend after changing these values.

---

## 3. Start a public tunnel

Pick one. The output gives you the public host for the env values above.

**Cloudflare Tunnel**

```powershell
cloudflared tunnel --url http://127.0.0.1:8000
```

Use the printed `https://<random>.trycloudflare.com` for both HTTPS and WSS (`wss://<random>.trycloudflare.com`).

**ngrok**

```powershell
ngrok http 8000
```

Use the printed `https://<random>.ngrok-free.app` for both HTTPS and WSS.

Quick check from another terminal:

```powershell
Invoke-WebRequest -UseBasicParsing "https://<public-host>/api/v1/health/ready"
```

It must return `200`. If it does not, fix the tunnel before touching Twilio.

---

## 4. Configure the Twilio number

Twilio Console → **Phone Numbers → Manage → Active numbers → your number**.

### Voice configuration

| Field | Value |
|---|---|
| A call comes in | **Webhook**, `POST`, `https://<public-host>/api/v1/telephony/twilio/voice` |
| Call status changes | `POST`, `https://<public-host>/api/v1/telephony/twilio/status` |

Do **not** paste the stream URL in the console. The voice webhook returns TwiML:

```xml
<Response>
  <Connect>
    <Stream url="wss://<public-host>/api/v1/telephony/twilio/stream?token=..."/>
  </Connect>
</Response>
```

Twilio then opens the bidirectional media stream to the backend.

### Optional but useful

- Set **Caller name lookup** off; the agent resolves the caller by ANI.
- Keep the number's voice capability enabled.
- If your account is in a trial, verify the destination/test phone number.

---

## 5. Register the DID and an agent in the app

Open `http://localhost:3000/admin?tab=telephony`.

1. **Agent pool → Add agent**
   - Code: `A1`
   - Name: `Riya`
   - Languages: `hi-IN,en-IN`
   - Max concurrent calls: `10` (lower to `1` if you want to test the busy promise quickly)
2. **Inbound DID registry**
   - Provider: `twilio`
   - Owned number: the Twilio E.164, e.g. `+91XXXXXXXXXX`
   - Label: `Twilio live test`
   - Agent: `A1` (or leave Auto / least-loaded)
   - Language: the language the agent should start in
   - Provider number SID: optional, e.g. `PN...`
3. Click **Link number to agent**. The badge changes from **PSTN off in demo** to **DID linked**.
4. Confirm the **Live wiring readiness** card says **ready for live test** and every required check is green.

The readiness endpoint is also available directly:

```powershell
$token = "<access-token>"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/telephony/readiness" `
  -Headers @{ Authorization = "Bearer $token" }
```

Expected shape:

```json
{
  "ready": true,
  "checks": [
    { "name": "twilio_auth_token", "ok": true, "required": true },
    { "name": "signature_validation", "ok": true, "required": true },
    { "name": "voice_webhook", "ok": true, "required": true },
    { "name": "status_webhook", "ok": true, "required": true },
    { "name": "media_bridge", "ok": true, "required": true },
    { "name": "active_number", "ok": true, "required": true },
    { "name": "agent_pool", "ok": true, "required": false }
  ]
}
```

If `ready` is false, fix the check it names before calling. Do not "test anyway" and then debug the call.

### Pre-flight bridge test (no phone call)

Once the readiness card is green, run the smoke script against the public tunnel. It posts a signed webhook, opens the public media WebSocket, and verifies greeting audio comes back. It does not dial your phone.

```powershell
# Same public host and token as the backend environment
$env:TWILIO_AUTH_TOKEN = "<twilio-auth-token>"

backend\.venv\Scripts\python.exe backend\scripts\telephony_smoke.py `
  --did "+91XXXXXXXXXX" `
  --webhook-url "https://<public-host>/api/v1/telephony/twilio/voice"
```

Expected:

```text
twiml stream: wss://<public-host>/api/v1/telephony/twilio/stream
media received: 40 frames, ... μ-law bytes, ...s wall clock
session: completed / no_order / channel=telephony_twilio
PASS: webhook, signed media token, WebSocket, μ-law bridge and TTS output work
```

If the pre-flight fails, the carrier call will fail for the same reason. Fix it first.

---

## 6. Make the first call

1. Call the Twilio DID from your test phone.
2. Watch the backend logs for:
   - `POST /api/v1/telephony/twilio/voice` 200
   - a WebSocket connection to `/api/v1/telephony/twilio/stream`
   - TTS/STT provider calls
3. Expected experience:
   - Greeting in the configured language within roughly 1–2 seconds.
   - The agent asks whether this is the mapped retailer.
   - Confirm identity; the agent loads the verified brief and suggests a product.
   - Ask for a pack quantity; the draft line and stock check appear.
   - Ask for an add-on; the agent suggests one cross-sell.
   - Ask it to read back and confirm.
   - Say an explicit yes; the order is confirmed.
4. Verify in the app:
   - **Orders** shows the confirmed order.
   - **Audit** shows call start, order draft and confirmation.
   - The call session is `completed` after hangup, with `provider_call_sid` recorded and an outcome.

### First-call caller identity

If your test phone is not mapped to a retailer, the first call creates a **provisional** retailer from the ANI. That is expected, but the agent will have no purchase history.

To test personalisation with an existing retailer:

1. Open **Retailers → R002 Modern Kirana Store → Edit**.
2. Put your test phone in the phone field and save. This links the ANI contact.
3. Call again; the agent resolves R002, loads the brief and uses the purchase history.

Unlink or remove the test phone afterwards if the environment is shared.

---

## 7. Verification checklist

| # | Check | Pass condition |
|---|---|---|
| 1 | Tunnel | `/api/v1/health/ready` returns 200 over HTTPS |
| 2 | Readiness | `ready: true`, all required checks green |
| 3 | Webhook | Twilio voice request returns 200 with `<Connect><Stream>` |
| 4 | Media bridge | Twilio WebSocket reaches `/twilio/stream`; greeting audio is audible |
| 5 | Language | Greeting and replies use the configured/retailer language |
| 6 | Identity | Agent asks once; verified brief follows |
| 7 | Stock | Agent quotes the mapped distributor snapshot, never "live" |
| 8 | Order line | Pack quantity added; stock ceiling enforced |
| 9 | Read-back | Exact line list, pack counts and subtotal; explicit yes required |
| 10 | Structured order | Order row + items + subtotal + `tax_status=unresolved` |
| 11 | Audit | Call start, draft, confirm actions visible |
| 12 | Hangup | Session becomes `completed`; no stale active call |
| 13 | Busy promise | With the mapped agent at capacity, caller hears the ~2 minute callback promise and a callback row exists |
| 14 | DNC | A suppressed retailer is rejected with the policy message |
| 15 | Status callback | Twilio `completed` closes the session even if the stream never opened |

---

## 8. Failure matrix

| Symptom | Likely cause | Fix |
|---|---|---|
| Twilio says the webhook failed / 404 | Wrong public URL or tunnel down | Check `TELEPHONY_PUBLIC_WEBHOOK_URL` and the tunnel |
| Webhook returns 403 | Signature validation failed | URL must match Twilio exactly; Auth Token must match; proxy must preserve host/scheme |
| "This number is not configured for inbound calls" | DID not registered, disabled, or `To` is not E.164 | Register the exact E.164, enable it, check provider=`twilio` |
| "The telephony media bridge is not configured" | `TELEPHONY_PUBLIC_WSS_URL` empty | Set the `wss://` host and restart |
| WebSocket closes `4401` | Media token invalid/expired or secret changed | Restart after secret changes; retry the call |
| WebSocket closes `4409` | Call session not active | Check for a stale active call or capacity rejection |
| WebSocket closes `4503` | Sarvam client unavailable | Check `SARVAM_API_KEY` and provider status |
| Greeting is silent | TTS failure or media frames not sent | Check backend logs for TTS errors; confirm `VOICE_STREAMING_TTS=true` |
| Audio is fast or clipped | Unpaced media frames | Fixed: the adapter now paces 20 ms μ-law frames and drops queued audio on barge-in |
| One-way audio / caller not heard | Inbound track filtered or VAD threshold wrong | Check `media.track`; tune `VOICE_VAD_THRESHOLD` (lower is more sensitive) |
| Caller is a provisional retailer | Phone is not linked to a retailer | Expected; map the phone in Retailers or keep the provisional record |
| Busy promise for the first call | Number mapped to an inactive/full agent | Activate the agent or use Auto / least-loaded |
| Session stays active after hangup | Status callback missing or wrong URL | Set `TELEPHONY_PUBLIC_STATUS_URL` and the Twilio status callback |
| Signature works in curl but not Twilio | Public URL mismatch (query string, host, http vs https) | Use the exact console URL in `TELEPHONY_PUBLIC_WEBHOOK_URL` |

---

## 9. Security and compliance

- Keep the Sarvam key and Twilio Auth Token in the backend environment only.
- Do not commit `.env` or paste tokens into the browser.
- Signature validation must be on for a real number.
- The media token is short-lived and scoped to one call session and organisation.
- No call recording is enabled.
- DNC is checked before the session is created; do not bypass it for a live test.
- Use only your own test phone for the first call.
- Outbound dialing to retailers requires consent and quiet-hours rules; it is not enabled here.

---

## 10. After the first successful call

### Outbound self-test

1. Set the outbound environment:

```powershell
$env:TELEPHONY_OUTBOUND_ENABLED = "true"
$env:TELEPHONY_PUBLIC_OUTBOUND_URL = "https://<public-host>/api/v1/telephony/twilio/outbound"
$env:TELEPHONY_OUTBOUND_TEST_ALLOWLIST = "+91XXXXXXXXXX"  # your own phone
$env:OUTBOUND_QUIET_START = "10:00"
$env:OUTBOUND_QUIET_END = "19:00"
$env:TWILIO_ACCOUNT_SID = "AC..."
$env:TWILIO_AUTH_TOKEN = "..."
```

2. Restart the backend.
3. Open **Admin → Telephony → Outbound call**.
4. Select a retailer for context, enter **your own phone**, keep **Operator self-test** checked, and place the call.
5. Answer the phone; the same agent greeting and media bridge should run.
6. Verify the call session and `outbound_attempts` row in the database/admin logs.
7. A non-allowlisted number must be rejected before the Twilio API call.

Retailer calls require the consent checkbox and evidence, the DNC check, and the calling window. Busy/no-answer schedules a callback retry; there is no unattended auto-dial loop yet.

### Other checks

1. Test the busy promise with `max_concurrent_calls=1` and two simultaneous calls.
2. Test DNC by suppressing a retailer and calling from its mapped phone.
3. Test a provisional inbound caller and verify it in the admin console.
4. Test the status callback by hanging up early; the session must close.
5. Only then wire a consent-gated auto-dial policy for due callbacks.

The next code milestone is outbound: a Twilio Calls API adapter that places a callback only after an explicit consent record and a DNC recheck.
