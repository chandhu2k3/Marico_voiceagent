# Inbound DID and Telephony Provider Architecture

- **Status:** Inbound registry, Twilio webhook, signed media bridge and μ-law adapter implemented.
- **Not enabled:** no Twilio account, number or public tunnel is configured in this environment.
- **Scope:** inbound calls to a DID that the organisation already owns. This is not a number purchase or a PSTN autodialer.

## 1. What the operator does

1. Buy or port a DID in Twilio (or another provider).
2. Point the provider's voice webhook at:
   `https://<public-host>/api/v1/telephony/twilio/voice`
   and the voice status callback at:
   `https://<public-host>/api/v1/telephony/twilio/status`
3. Set the backend environment:
   ```text
   TELEPHONY_PUBLIC_WSS_URL=wss://<public-host>
   TELEPHONY_PUBLIC_WEBHOOK_URL=https://<public-host>/api/v1/telephony/twilio/voice
   TELEPHONY_PUBLIC_STATUS_URL=https://<public-host>/api/v1/telephony/twilio/status
   TWILIO_ACCOUNT_SID=...
   TWILIO_AUTH_TOKEN=...
   TWILIO_VALIDATE_SIGNATURE=true
   ```
4. Open **Operations → Telephony**, enter the owned number, agent name and language, and link it.
5. Call the DID. Twilio posts the call, the resolver matches the caller's ANI, a call session opens, and the media stream is bridged.

The number is data, not code. The same flow works for a second DID without a deploy.

## 2. Request flow

```text
Retailer dials DID
  → Twilio voice webhook (form: To, From, CallSid)
  → TelephonyNumber lookup by To
  → caller resolution by ANI (retailer match or provisional record)
  → CallSession (channel=telephony_twilio, provider_call_sid=CallSid)
  → TwiML: <Connect><Stream url="wss://.../telephony/twilio/stream?token=..."/>
  → Twilio Media Stream
  → μ-law 8 kHz → PCM16 16 kHz
  → existing VAD / STT / tools / TTS pipeline
  → WAV/PCM 16 kHz → μ-law 8 kHz → paced 20 ms Twilio media frames
```

A separate Twilio status callback closes the session when the carrier reports
`completed`, `busy`, `failed`, `no-answer` or `canceled`, even if the media
stream never opened.

The media bridge reuses `VoiceSessionRunner`, the same tool executor, order state, barge-in, takeover, language switching and call-session guards as the browser console. The adapter only changes the audio transport.

## 3. Data model

`telephony_numbers` is organisation-scoped:

| Field | Purpose |
|---|---|
| `provider` | `twilio`, `plivo` or `exotel` |
| `phone_e164` | The owned DID, unique per organisation |
| `label` | Operator-facing name |
| `agent_name` | Agent persona shown to the operator |
| `language_code` | Default inbound language |
| `status` | `active` or disabled |
| `inbound_enabled` | Kill switch without deleting the number |
| `provider_number_sid` | Optional provider identifier |
| `notes` | Free text |

`call_sessions.provider_call_sid` stores the carrier CallSid so the status
callback can close the right session. It is set when the inbound session is
created.

Nothing in the table authorises a call to a synthetic workbook contact. It only routes calls that already arrive.

## 4. Security

- The webhook can validate `X-Twilio-Signature` with `TWILIO_AUTH_TOKEN`.
- The media WebSocket uses a short-lived JWT with `type=telephony_media`, the call session and organisation. It is not a user access token.
- The call session must still be `active`; stale or completed sessions close with `4409`.
- DNC, one-active-call-per-retailer and the organisation capacity cap are checked before the TwiML is returned.
- Unknown ANI creates a clearly provisional record; it never assumes a real name.

## 5. Audio conversion

- Twilio inbound: base64 μ-law, 8 kHz, 20 ms frames.
- `audioop.ulaw2lin` → PCM16 8 kHz → `ratecv` to 16 kHz for STT/VAD.
- TTS outbound: 16 kHz PCM16/WAV → `ratecv` to 8 kHz → `lin2ulaw` → 160-byte media frames.
- Frames are queued and sent at Twilio's 20 ms cadence. This avoids the clipped/fast audio produced when a whole read-back is written to the socket in one burst.
- Barge-in increments a playback epoch, drains queued frames, sends Twilio `clear`, and drops any stale frame that was waiting on the pacing timer.

VAD energy is configurable through `VOICE_VAD_THRESHOLD` because browser audio
and PSTN μ-law levels differ.

`audioop` is deprecated in Python 3.13. Before upgrading Python, replace it with a small μ-law/rate-conversion module or `audioop-lts`.

## 5.1 Agent pool and load balancing

`agents` are organisation-scoped routing targets with a code, name, language list, status and `max_concurrent_calls`.

- A number with `agent_id` routes to that agent.
- A number without an agent routes to the least-active active agent at admission.
- The resolver counts active sessions per agent inside the organisation advisory lock, so a burst cannot assign every call to the same agent.
- A full agent is skipped; if every agent is full, the webhook returns a busy TwiML message rather than opening a runner.
- `call_sessions.agent_id` makes the assignment auditable and lets the dashboard show `active/max`.

This is database admission, not an external L7 load balancer. A multi-region deployment would use a shared admission service or provider-side routing. The organisation cap defaults to 100; per-agent ceilings are typically 10–20.

When every agent is at capacity, or the retailer already has an active call, the Twilio webhook creates a priority callback due in about two minutes and returns a spoken promise. The callback appears in the due inbox instead of dropping the caller.

## 5.2 Live readiness check

`GET /api/v1/telephony/readiness` (sales read permission) checks:

- Twilio Auth Token present.
- Signature validation enabled.
- Public voice webhook over HTTPS.
- Public status callback over HTTPS.
- Public media bridge over WSS.
- At least one active inbound number.
- Active agent pool (warning only; calls can run without an assignment).

The admin Telephony tab renders the same checks as **Live wiring readiness**.
No check places a call or spends provider credit.

## 6. Provider abstraction

The provider-specific parts are deliberately small:

| Provider | Current state | Next step |
|---|---|---|
| Twilio | Voice webhook + Media Streams adapter | Live sandbox call |
| Plivo | Number registry only | Audio Streams adapter + XML |
| Exotel | Number registry only | AgentStream/WebSocket adapter |

To add another provider, implement its webhook-to-TwiML equivalent and a transport adapter with the same `receive` / `send_json` / `close` contract as `TwilioMediaAdapter`. The conversation, tools, order state and compliance checks do not change.

## 7. What is still required for production

1. A real Twilio account, DID, public HTTPS/WSS tunnel or deployment, and signature validation enabled.
2. A load test on media streams; Twilio concurrency and per-minute cost are the real scale constraints.
3. Consent/recording policy, quiet hours and frequency caps before outbound dialing.
4. Carrier failover and retry policy; the status callback now closes terminal calls, but there is no carrier failover.
5. A human transfer endpoint for warm transfer; the current takeover is a browser pause.
6. An outbound campaign dialer. The browser campaign queue is not a PSTN autodialer; Twilio outbound Calls API would be a separate, consent-gated adapter.
