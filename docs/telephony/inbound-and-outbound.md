# Inbound and Outbound Calling on Twilio

- **Goal:** one agent that can answer inbound calls and place outbound calls to retailers, with consent, DNC and operational controls.
- **Current state:** inbound is implemented and smoke-tested. Operator-initiated outbound is implemented with consent, allowlist, quiet hours, retry scheduling and a Twilio Calls API adapter. Unattended auto-dial is not enabled.
- **Last updated:** 2026-12-10

---

## 1. The short answer

A single Twilio number can do both:

| Direction | How it works |
|---|---|
| Inbound | Caller dials the DID → Twilio calls the number's **voice webhook** → our existing media bridge |
| Outbound | Our backend calls the Twilio **Calls API** with `From` = the Twilio number and `To` = the retailer → retailer answers → Twilio fetches our outbound TwiML → media bridge |

Outbound is **not** a console toggle on the number. It is an authenticated API call we make. The same DID can be the inbound line and the outbound caller ID.

### The India catch

Twilio blocks outbound calls **from** Indian `+91` numbers (Do Not Originate policy), and Twilio's India catalogue is toll-free `+91 800`, which is **inbound-only**. Outbound calls **to** India must originate from a **non-Indian** number.

So "one Indian number for both" is not possible on Twilio.

---

## 2. Number strategy

| Setup | Inbound | Outbound to India | Verdict |
|---|---|---|---|
| **One US local number** | Yes, callers dial the US number | Yes, from the US number | **Best for the prototype test.** One number, both directions |
| **India toll-free + US local** | Yes, domestic `000 800...` | Yes, via the US number | Closest Twilio-only India setup; two numbers and regulatory review |
| **One India toll-free** | Yes | **No** — toll-free is inbound-only | Inbound-only demo |
| **Exotel / Plivo Indian number** | Yes | Yes, domestic Indian caller ID | **Production India**, but their media adapters are not implemented |
| **Any `+91` number as outbound caller ID** | — | **No** — blocked by Twilio | Not possible on Twilio |

### Recommendation

1. **Now:** buy one US local Voice number. Use it for inbound and for the first outbound self-test.
2. **Later:** decide whether production India needs an India-licensed carrier (Exotel/Plivo). That is a carrier and compliance decision, not an agent change.
3. Do not design around an Indian `+91` outbound caller ID on Twilio; it will fail.

Costs to confirm in the console: number rental, inbound minutes, outbound minutes to India, Media Streams, and your carrier's international rate when you call a US number.

### The free trial will not work for this bridge

Twilio strips the `<Stream>` verb on trial accounts and restricts outbound Calls API requests to Twilio template URLs. Both directions need a paid account. After upgrading, Twilio includes a first month free for a US local number, 75 voice minutes, 30 Media Streams minutes, 150 TTS units and 150 STT units; usage after that is metered. Plan for a payment method, even if the first short test fits inside the free units.

---

## 3. Outbound call flow

```text
Due callback / operator click / campaign member
        │
        ▼
Consent check ──► DNC check ──► quiet hours ──► agent capacity
        │
        ▼
Create CallSession(direction=outbound, channel=telephony_twilio_outbound)
        │
        ▼
POST https://api.twilio.com/2010-04-01/Accounts/{Sid}/Calls.json
   From = Twilio DID
   To   = retailer phone (E.164)
   Url  = https://<host>/api/v1/telephony/twilio/outbound?token=<call token>
   StatusCallback = https://<host>/api/v1/telephony/twilio/status
   Record = false
        │
        ▼
Retailer answers
        │
        ▼
Twilio fetches the outbound TwiML URL
        │
        ▼
<Connect><Stream url="wss://<host>/api/v1/telephony/twilio/stream?token=<media token>"/>
        │
        ▼
Same VoiceSessionRunner, tools, order state and media adapter
        │
        ▼
Status callback: completed / busy / no-answer / failed / canceled
        │
        ├── completed → mark callback/campaign member called
        ├── busy/no-answer → retry policy or reschedule
        └── failed → notify operator, stop retrying
```

The outbound media stream is the same WebSocket endpoint as inbound. The adapter does not care which side dialled.

### Greeting

`generate_greeting` already writes an outbound-style opening line ("Riya from Marico… two minutes for this month's order"). Outbound reuses it. For inbound, a shorter "thank you for calling" variant can be added later.

---

## 4. What we need to add

### 4.1 Data model

| Change | Why |
|---|---|
| `call_sessions.direction` (`inbound` / `outbound`) | Reporting, greeting choice, operator view |
| `call_sessions.consent_id` | Links the call to the consent evidence |
| `call_sessions.test_call` | Separates operator self-tests from retailer calls |
| `telephony_numbers.outbound_enabled` | A number can be inbound, outbound or both |
| `call_consents` | Who consented, to which number, when, source and evidence |
| `outbound_attempts` | Attempt number, Twilio CallSid, status, error code, timestamps |
| `callbacks.attempts` already exists | Reuse for callback retries |

A minimal consent row:

```text
retailer_id, phone_e164, status (granted/revoked), source,
granted_at, expires_at, evidence, actor_user_id
```

Sources: `retailer_callback_request`, `inbound_call_request`, `operator_attested`, `operator_self_test`, `web_form`.

### 4.2 Twilio adapter

New module: `backend/app/modules/telephony/outbound.py`

```text
place_call(account_sid, auth_token, from_number, to_number, answer_url, status_callback)
    → POST /Calls.json
    → returns provider CallSid or a structured Twilio error
```

Use `httpx` with a short timeout. Do not log the Auth Token or the full destination number.

### 4.3 API endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/telephony/outbound/calls` | Operator/callback/campaign outbound request |
| `GET /api/v1/telephony/twilio/outbound` | TwiML fetched by Twilio when the retailer answers |
| `GET /api/v1/telephony/outbound/attempts` | Attempt history |
| `POST /api/v1/telephony/outbound/calls` with `test_call=true` | Guarded self-test to an allowlisted operator phone |

The outbound request should accept `retailer_id`, `phone_e164` (or use the primary contact), `callback_id`, `campaign_member_id`, `consent_evidence`, and `confirm`.

### 4.4 Gates, in order

1. **Consent** — active consent for that number; otherwise reject.
2. **DNC** — recheck immediately before dialling; suppression wins over consent.
3. **Quiet hours** — configurable window in `Asia/Kolkata`, and the retailer's preferred calling window where present.
4. **Agent capacity** — reserve an agent and a concurrency slot before dialling.
5. **One active call per retailer** — reject a second outbound call.
6. **Calling limits** — max attempts, backoff, daily frequency cap, dial rate limit.
7. **Number** — `outbound_enabled`, and for India the `From` must not be `+91`.

### 4.5 Status handling

Twilio's status callback already closes terminal calls. Extend it for outbound:

| Status | Behaviour |
|---|---|
| `queued`, `initiated`, `ringing` | Update attempt, keep the session active |
| `in-progress` / answered | Mark answered; the media stream is now running |
| `completed` | Complete the callback/member; outcome from the conversation |
| `busy`, `no-answer` | Release capacity; schedule a retry |
| `failed`, `canceled` | Release capacity; record the Twilio error; notify the operator |

Do not retry a DNC number, an invalid number, or a consent-revoked number.

---

## 5. Consent and compliance

Outbound calling is the higher-risk direction. The prototype must not become a robocaller.

- **Explicit consent per number.** A callback request from the retailer is consent for that callback, not for future campaigns. Campaign calls need a separate opt-in.
- **DNC always wins.** Recheck at dial time, not only at queue time.
- **Quiet hours** and frequency caps are mandatory.
- **No recording** in this build.
- **Audit every attempt**: who requested it, which consent, which number, which agent, Twilio result.
- **India:** commercial calls need consent; unsolicited calls can be treated as UCC under TRAI rules. High-volume short-duration outbound to India may be blocked by carriers.
- **Self-tests** go only to an allowlisted operator phone, with an explicit confirmation flag.

---

## 6. Phased implementation

### Phase 1 — self-test outbound (implemented)

- Twilio Calls API adapter in `backend/app/modules/telephony/outbound.py`.
- `POST /api/v1/telephony/outbound/calls` with `test_call=true` and an allowlisted operator phone.
- `POST /api/v1/telephony/twilio/outbound` returns the media TwiML when the call is answered.
- Call **your own phone**, hear the greeting, confirm the media bridge, hang up.

### Phase 2 — callback outbound (partially implemented)

- `call_consents`, `call_sessions.direction`, `test_call` and `outbound_attempts` are in place.
- Operator-initiated callback calls accept `callback_id`; consent, DNC and quiet hours are gates.
- Busy/no-answer status callbacks reschedule the callback and record the attempt.
- Unattended auto-dial of every due callback is deliberately not enabled yet.

### Phase 3 — campaign outbound

- Campaign dispatcher: one call per available agent, not a browser auto-advance.
- Quiet hours, frequency caps, retry rules, dispositions.
- Per-campaign consent source and audit.
- Analytics: dialled, answered, completed, no-answer, busy, failed, order conversion.

---

## 7. Test plan

| Test | Expected |
|---|---|
| Self-test to allowlisted phone | Twilio calls the phone, greeting plays, hangup closes the session |
| Self-test to a non-allowlisted number | Rejected before the Twilio API call |
| Outbound with no consent | Rejected with `consent_required` |
| DNC retailer | Rejected even with stale consent |
| Outside quiet hours | Rejected or scheduled for the next window |
| Agent at capacity | Queued, not dialled |
| Busy / no-answer | Retry scheduled, attempt recorded |
| `completed` | Callback/member marked called; order flow works |
| Duplicate click | One call, not two (idempotency key) |
| Invalid E.164 | Rejected before Twilio |
| Twilio API error | Structured error, audit, no orphan active session |

Mocks the Twilio REST call in tests; no real dialling in CI.

---

## 8. Configuration

```text
TWILIO_ACCOUNT_SID=AC...
TWILIO_AUTH_TOKEN=...
TELEPHONY_OUTBOUND_ENABLED=false
TELEPHONY_OUTBOUND_TEST_ALLOWLIST=+91XXXXXXXXXX
OUTBOUND_MAX_ATTEMPTS=3
OUTBOUND_RETRY_MINUTES=15
OUTBOUND_QUIET_START=10:00
OUTBOUND_QUIET_END=19:00
OUTBOUND_TIMEZONE=Asia/Kolkata
OUTBOUND_DIAL_RATE_PER_SECOND=1
```

Defaults stay off. A production deployment must explicitly enable outbound.

---

## 9. Immediate recommendation

1. Buy **one US local Voice number** on Twilio (paid account; trial blocks `<Stream>`).
2. Use it for inbound now.
3. Set `TELEPHONY_OUTBOUND_ENABLED=true`, the outbound URL and the test allowlist.
4. Run the self-test to your own verified phone from the Telephony tab.
5. Only after that works, enable retailer callback calls and campaigns.

For a true Indian two-way line with an Indian caller ID, plan an Exotel or Plivo adapter later. Twilio cannot provide that outbound caller ID.
