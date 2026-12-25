# Real-Time Voice Architecture

- **Status:** Implemented prototype (browser audio, not PSTN)
- **Related:** `docs/architecture/call-lifecycle.md`, `docs/decisions/decision-log.md`, `docs/reports/phase-3-implementation.md`
- **Code:** `backend/app/modules/voice`, `backend/app/api/v1/endpoints/voice.py`, `frontend/src/features/sales/live-console.tsx`

## 1. Channel and disclosure

The implemented channel is a **live browser audio session**:

- Microphone capture in the browser.
- Persistent WebSocket to the FastAPI backend.
- Server-side VAD, STT, LLM and TTS.
- Audio playback in the browser.

It is not an outbound telephone call. `ALLOW_REAL_CALLS=false`, the telephony adapter is `mock`, and no telephony provider is contacted. The UI and API responses say “Live browser audio session. This is not a PSTN telephone call.”

A PSTN adapter can be added later behind the existing `TelephonyAdapter` boundary; it must not change the domain tools or order rules.

## 2. Pipeline

```text
Browser microphone (48 kHz float)
  → downsample to 16 kHz PCM16 mono, 100 ms frames
  → WebSocket JSON/binary session
  → server energy VAD + pre-roll
  → WAV wrap → Sarvam Saaras STT (auto-detect, language_code="unknown")
  → user transcript event
  → Sarvam-105B-conversations chat with typed tools
  → deterministic domain tools (PostgreSQL)
  → assistant text
  → sentence/word chunking (45 chars, first chunk ~30 chars)
  → Sarvam Bulbul TTS per chunk (16 kHz WAV)
  → WebSocket audio events
  → browser audio queue
```

The browser and server keep **one persistent WebSocket per call**. The connection is not reopened per turn.

## 3. Turn state machine

```text
idle
  → listening          (session ready; greeting may be speaking)
  → thinking            (VAD finalised an utterance / typed text received)
  → speaking            (TTS chunks arriving)
  → listening
  → ended
```

Barge-in path:

```text
speaking
  → browser detects local speech above threshold
  → stop current audio + clear queued audio
  → send {"type":"barge_in"}
  → server cancels further TTS for that reply
  → listening / thinking for the new utterance
```

Server-side VAD also cancels TTS when it sees new speech energy.

## 4. WebSocket protocol

Endpoint:

```text
WS /api/v1/voice/sessions/{session_id}/stream?token=<access-token>
```

The access token is validated as a normal JWT and the session must belong to the same organisation. The token is in the query string because browser WebSocket clients cannot set arbitrary headers; this is a local-demo trade-off and must be replaced by a short-lived realtime ticket before production.

### Client → server

| Message | Meaning |
|---|---|
| Binary frame | PCM16 little-endian mono 16 kHz audio |
| `{"type":"text","text":"..."}` | Typed retailer turn; same agent pipeline, STT skipped |
| `{"type":"barge_in"}` | Interrupt current TTS playback |
| `{"type":"takeover","active":true\|false}` | Pause the agent for a human, or hand it back |
| `{"type":"end"}` | End the session and record the disposition |

### Server → client

| Message | Meaning |
|---|---|
| `{"type":"ready", ...}` | Session accepted, retailer, language, disclaimer, capabilities |
| `{"type":"state","value":"listening\|thinking\|speaking\|human"}` | Agent state |
| `{"type":"language","value":"te-IN","label":"Telugu"}` | The agent switched voice language |
| `{"type":"control","action":"stop_audio"}` | Flush queued playback immediately |
| `{"type":"transcript","role":"user\|assistant","text":"..."}` | Final transcript line |
| `{"type":"tool","name":"...","ok":true,"summary":"..."}` | Verified tool activity |
| `{"type":"order","order":{...}}` | Authoritative order summary after a mutation |
| `{"type":"audio","mime":"audio/wav","chunk_index":0,"data":"<base64>"}` | TTS chunk |
| `{"type":"metrics","turn":{...}}` | STT, LLM, TTS-first and end-to-speech latency |
| `{"type":"error","message":"..."}` | Honest failure message |
| `{"type":"ended","outcome":"...","metrics":[...]}` | Session closed |

## 5. VAD and audio handling

- Sample rate: 16 kHz, mono, signed 16-bit little-endian.
- Frame size: 100 ms (1,600 samples, 3,200 bytes).
- Speech threshold: RMS ≥ 0.010 (normalised; lowered for quiet microphones).
- Pre-roll: up to 300 ms before speech onset.
- Minimum utterance: 450 ms.
- End-of-speech: 550 ms of silence (`VOICE_VAD_SILENCE_MS`).
- Maximum utterance: 20 s (`VOICE_MAX_TURN_SECONDS`).
- WAV is built only for the final utterance, not the whole call.
- The API provider limit for REST STT is respected (short utterances).

### Barge-in and human takeover

When RMS speech is detected while the agent is speaking, the runner:

1. sets `cancel_speaking` and stops sending new TTS chunks;
2. sends `control/stop_audio`, so the browser clears its playback queue;
3. discards late audio on the client until the next `speaking` state;
4. treats the new utterance as the next turn instead of continuing the old reply.

A typed line uses the same rule. The reader loop calls `begin_barge_in()` before queueing the line, so a new typed question stops the current playback immediately and is answered next. The test `test_typed_message_while_speaking_stops_playback` covers this path.

An operator can send `takeover active=true`. The runner stops playback, sets `state=human`, ignores retailer audio/text turns, and writes `outcome=transferred` if the call ends during takeover. `active=false` returns to `listening`. This is a browser-level pause, not a SIP warm transfer; a production handoff needs a human endpoint and an audio bridge.

Browser-side barge-in uses a higher threshold (0.055) over two frames to reduce false positives from speaker echo. The console also provides a manual **Interrupt** button.

## 6. Conversation and tools

The system prompt defines Riya, the Marico sales representative, the retailer context and the non-negotiable rules. The LLM chooses tools; the backend executes them.

Implemented tools:

- `verify_identity`
- `get_retailer_profile`
- `get_purchase_history`
- `search_products`
- `get_inventory`
- `set_order_item`
- `remove_order_item`
- `get_order_summary`
- `confirm_order`
- `record_callback`
- `record_complaint`
- `mark_do_not_call`
- `escalate_to_human`
- `end_call`

Deterministic guards outside the prompt:

1. **Verified retailer brief:** after identity, a compact brief is computed once from the database (top SKUs, lapsed SKU, preferences, last order, recommended replenishment/cross-sell, snapshot stock) and injected into the system prompt. Profile/history tools are removed for that turn, eliminating 2–3 sequential LLM/tool rounds.
2. **Language-agnostic identity:** the greeting asks the identity question; a clear affirmative on the first retailer turn confirms identity in any supported language. The agent is instructed not to ask for the name again; a deterministic fallback replaces an identity-loop reply.
3. **Order capture:** when the retailer states a quantity and an order verb, the first LLM call is forced to `set_order_item`. Explicit pack size and pack count are parsed from the retailer text and override model guesses. Purchase-history SKU leakage is blocked unless the SKU was spoken.
4. **Box/carton guard:** “box”, “carton” or “case” without an explicit pack count is never treated as packs. All tools are withheld for that turn, and a server-side guard blocks `set_order_item` if the model still calls it.
5. **Confirmation:** when the retailer confirms after a read-back that asked for confirmation, the first call is forced to `confirm_order` with the retailer’s words.
6. **Stock:** quantities are validated against the mapped distributor’s snapshot line.
7. **Order state:** the latest verified order is injected into the system prompt; the model is told it is authoritative and must not read back from memory.
8. **Product resolution:** pack identity is resolved by catalogue tokens plus pack size, including common Indic-script product words. Ambiguity returns candidates; it never guesses.

The LLM cannot set a price, confirm an order without explicit confirmation text, bypass stock validation, remove a suppression or create a confirmed order directly.

### Language switching

Saaras is called with `language_code="unknown"` (configurable through `VOICE_STT_AUTO_LANGUAGE`) and returns the detected language. The runner updates `ctx.language_code` before the next LLM call and sends a `language` event to the browser.

A typed line has no STT metadata, so the runner detects an explicit language name (for example “Telugu”, “तेलुगु”, “తెలుగు”) or the script of the text. The system prompt lists the 11 Bulbul voice languages and instructs the model to switch immediately and never claim a Hindi/English-only limit. TTS uses the updated language code.

The supported voice set is Hindi, English, Telugu, Tamil, Gujarati, Marathi, Kannada, Malayalam, Bengali, Punjabi and Odia. Saaras can transcribe more languages, but the agent does not claim a voice Bulbul cannot synthesise.

### Streaming TTS

`SarvamTTSStream` keeps a Bulbul WebSocket open for the call. Each turn sends a `config` (language, speaker, 16 kHz, `linear16`), the reply text, and `flush`. Audio chunks are forwarded to the browser as `audio_pcm`, where an `AudioContext` schedules PCM buffers. On barge-in the server closes the TTS socket and sends `stop_audio`; the browser stops scheduled sources. If the socket fails, the runner falls back to the REST WAV path.

Measured on 2026-12-10: TTS first chunk 238–259 ms, turn-to-first-audio 557–965 ms. This is a real improvement over the previous 1.7 s TTS first chunk. The REST path remains available through `VOICE_STREAMING_TTS=false`.

STT is still REST with auto-detect (`language_code=unknown`); streaming STT with partials is the next latency step.

## 7. Latency

Measured locally, 2026-12-09, after the first optimisation pass:

| Segment | Range |
|---|---|
| STT (REST, 7–8 s utterance) | 0.52–0.96 s |
| LLM turn (1–4 tool rounds) | 0.26–1.1 s |
| TTS time to first chunk (streaming) | 0.24–0.26 s measured; REST fallback 0.35–1.9 s |
| Simple identity / discovery turn | 0.7–1.3 s |
| Order line turn (stock + line write) | 1.9–2.6 s (2.54 s latest) |
| Confirmation turn | 1.7–3.0 s |

The improvement steps:

1. Preload the verified retailer brief once, removing 2–3 sequential context tool calls.
2. Omit identity/context tools when they are no longer needed.
3. Split speech at 45 characters, with a ~30-character first chunk, and synthesise up to three chunks in parallel; the shorter first chunk starts playback sooner while later audio is ready before playback catches up.
4. Use a 550 ms VAD silence window.
5. Measure voice turns from the last speech frame, including endpointing; measure typed turns from pipeline start, not queue arrival.

The <1 s target is met for simple turns, not for order-mutation turns. Streaming TTS is implemented; STT is still REST. The next step is streaming STT with partial transcripts, then tuning order-tool rounds. The UI reports per-turn latency rather than claiming a benchmark.

## 8. Failure handling

| Failure | Behaviour |
|---|---|
| Missing/invalid Sarvam key | Session creation returns HTTP 503 with `voice_provider_not_configured` |
| STT returns empty | Turn is ignored and state returns to listening |
| Chat provider error | User sees an honest error; agent offers a callback |
| TTS error | Error event; no fake audio |
| Session not active | WebSocket closes with code 4409 |
| Invalid token | WebSocket closes with code 4401 |
| Retailer DNC | Session creation rejected with HTTP 409 |
| Provider outage | No fabricated success; callback/escalation tools remain the path |
| Browser mic denied | Typed fallback and scenario chips remain available |

## 9. Data and privacy

- Retailer data is synthetic.
- No phone numbers exist; `Synthetic_Contact_ID` is not dialable.
- Recording is disabled and never requested.
- The Sarvam key stays server-side and is never sent to the browser.
- The browser sends audio only to the local backend, which forwards it to Sarvam STT/TTS.
- Transcripts and latency metrics are persisted in `call_sessions` for the demo.
- Logs avoid raw tool arguments that may contain Indic text or personal data.

## 10. Path to telephony and scale

1. Add a real `TelephonyAdapter` (Plivo/Exotel/other) with bidirectional media WebSocket and webhook signature verification.
2. Implement a short-lived realtime ticket instead of a query-string JWT.
3. Move the voice runner to its own process (`realtime_main.py`) and use Redis for session ownership.
4. Add queue-based campaign dispatch with per-provider concurrency and rate limits.
5. Add provider failover, circuit breakers and per-tenant cost controls.
6. Persist turn-level latency and provider errors for p50/p95 monitoring.
7. Scale PostgreSQL with read replicas for context reads and partition call/transcript tables.
8. Add recording only after legal/privacy approval, with explicit consent and retention.

The current prototype demonstrates the conversation, tool boundary and order confirmation; it does not claim production scale or PSTN compliance.

## 11. Concurrency on one number

A phone number is a route, not a session. A DID can carry many simultaneous calls; the provider assigns each leg a unique call/stream ID, and each WebSocket connection gets its own `VoiceSessionRunner`, transcript, order context and TTS queue. One call cannot read or mutate another call's turn state.

Prototype guards:

- One active call per retailer (`409 call_in_progress`).
- Active rows older than 30 minutes are treated as stale and completed as `abandoned`.
- An organisation-wide cap (`VOICE_MAX_CONCURRENT_CALLS`, default 10) returns `429 call_capacity_reached`.
- Admission is atomic: a PostgreSQL transaction advisory lock, keyed by organisation, covers stale cleanup, the capacity count and the insert.
- Different retailers may run concurrently.
- The browser surfaces the structured error instead of silently failing.

Not yet production-grade:

- The advisory lock is database-local; a multi-region deployment needs Redis or provider-side admission.
- There is no fair queue or hold message when capacity is exhausted.
- No per-number rate limit or abuse control.
- No load test has been run.

For telephony, the gateway must also map the provider call/stream ID to the internal call session, repeat the DNC check at answer time, and release the concurrency slot on hangup, timeout or media failure.
