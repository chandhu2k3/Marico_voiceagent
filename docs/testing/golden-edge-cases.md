# Golden Edge-Case Set

- **Version:** 2026-12-10
- **Machine-readable source:** `docs/testing/golden-set.json`
- **Cases:** 54 (42 P0, 12 P1; 24 automated, 4 partial, 26 manual live-voice)
- **Scope:** browser voice prototype; no PSTN, no recording, synthetic data only
- **Owner:** engineering; business sign-off still required for GST, distributor names, consent and SLA values

This is the regression set we run before a demo and after any prompt, tool or UI change. It separates deterministic backend behaviour from live voice quality, because a passing API test does not prove the agent sounded right.

## 1. How to run

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -q
```

The suite validates the golden-set file itself (`tests/unit/test_golden_set.py`) and the deterministic cases that can run without Sarvam or a microphone. Live voice cases are manual because they depend on STT quality, network latency and the speaker's accent.

For a live run:

1. Start the backend with `VOICE_ADAPTER=sarvam` and `LLM_ADAPTER=sarvam`.
2. Open `http://localhost:3000`, sign in, select **R002 Modern Kirana Store**.
3. Start the call, enable the mic, run the scenarios below.
4. Record the observed latency from the UI; do not copy a previous number.

## 2. Coverage map

| Category | Cases | What it protects |
|---|---:|---|
| Inbound identity | INB-01–06 | ANI matching, duplicate review, provisional records, staff answering |
| Identity | IDN-01–02 | No history before verification, wrong-number handling |
| Language | LANG-01–04 | Hindi, Gujarati, Telugu switch, mid-call switch |
| Quantity and packs | QTY-01–04 | Boxes are not packs, absolute counts, 5 L = quantity 1 |
| Catalogue | CAT-01–02 | Pack identity, no invented SKU or price |
| Stock | STK-01–03 | Snapshot semantics, oversell, missing distributor |
| Pricing and tax | PRC-01–02 | No GST rate, no invented discount or scheme |
| Order lifecycle | ORD-01–05 | Read-back, explicit confirmation, revision, idempotency |
| Human intervention | HUM-01–05 | Barge-in, takeover, late audio, silence, typed interruption |
| DNC | DNC-01–03 | Pre-call suppression, in-call opt-out, audited removal |
| Follow-up | CBK-01–04 | Callback queue, due scheduling, busy promise, complaint escalation |
| Reliability | REL-01–06 | Concurrent calls, capacity, stale sessions, provider failure, disconnect |
| Notifications | NTF-01 | Outbox consumer projection, replay safety, read state |
| Campaigns | CMP-01 | DNC exclusion, queue progress, call/member linkage |
| Security | SEC-01–03 | Tenant scoping, WebSocket auth, RBAC |

## 3. Critical behaviours and acceptance

### 3.1 Human barge-in

**Trigger:** the retailer speaks while the agent is mid-sentence.

**Expected:**

- The server stops the current turn and cancels pending TTS.
- It sends `{type: "control", action: "stop_audio"}`.
- The browser drops queued audio and ignores late chunks until the next `speaking` state.
- The agent does not continue the interrupted sentence.
- The new utterance is transcribed and handled as the next turn.

**Automated evidence:** `tests/unit/test_voice_guards.py::test_barge_in_stops_playback_and_marks_listening`.

**Manual check:** start a long reply, speak over it, confirm playback stops within the silence window and the agent answers the new point.

### 3.2 Operator takeover

**Trigger:** the operator presses **Take over**.

**Expected:**

- The agent stops speaking immediately.
- The server ignores further retailer turns until **Resume agent**.
- The UI shows a human-takeover banner.
- On resume, the agent sends `listening` and the operator re-enables the mic.
- The call outcome is `transferred` if it ends during takeover.

**Automated evidence:** `tests/unit/test_voice_guards.py::test_takeover_pauses_agent_processing`.

### 3.3 Concurrent calls on one number

One DID can carry many simultaneous calls. The number is not the session key: the provider supplies a unique call/stream ID, and each stream gets its own runner, transcript and order context. The current prototype enforces one **active call per retailer** and allows different retailers to be called at the same time.

**Expected:**

- Two calls for different retailers both run while capacity remains.
- A second call for the same retailer returns HTTP 409 `call_in_progress`.
- A stale active session older than 30 minutes does not block forever.
- When the organisation limit is reached, the next call returns HTTP 429 `call_capacity_reached`.
- Admission is atomic: two simultaneous requests cannot both take the last slot.
- The second browser tab shows the structured error, not a silent failure.

**Automated evidence:** `tests/integration/test_call_lifecycle.py::test_one_active_call_per_retailer`, `test_stale_active_call_does_not_block_forever`, `test_organisation_concurrency_cap`, `test_concurrent_admission_is_atomic`.

**Scale note:** the capacity count and insert are serialised per organisation with a PostgreSQL transaction advisory lock, so multiple API workers sharing one database cannot race past the cap. There is still no load test or fair queue; a multi-region deployment should add Redis or provider-side admission.

### 3.4 Unknown inbound caller

**Expected:**

- No record is created on the first attempt if a name candidate exists.
- Candidates are shown for review.
- Creating anyway produces a `provisional` retailer and links the number.
- A second call from the same number matches the provisional record.
- The operator verifies or edits it in `/admin`.

**Automated evidence:** `tests/integration/test_retailer_admin.py`.

### 3.5 Boxes, cartons and litres

**Expected:**

- “10 box” creates no line and asks for sellable packs.
- The tool set is cleared for that turn and `set_order_item` is also blocked server-side.
- A 5-litre pack is quantity 1; no litre-to-pack conversion exists.

**Automated evidence:** `tests/unit/test_voice_guards.py`.

### 3.6 Confirmation

**Expected:**

- The read-back comes from the latest persisted order, not memory.
- “Haan, confirm kar do” confirms.
- “Nahi, confirm mat karo” does not.
- A changed line invalidates the previous summary and requires a new read-back.
- Replaying the same confirmation does not create a second order or outbox event.

**Automated evidence:** `tests/unit/test_voice_guards.py::test_confirmation_rejects_negative_answers`; `tests/integration/test_order_revision.py::test_stale_readback_cannot_confirm_a_changed_order` and `test_confirmation_replay_does_not_duplicate_the_outbox_event`.

### 3.7 Outbox consumer and notifications

**Trigger:** an order, callback, complaint, DNC change or user creation writes an outbox event.

**Expected:**

- The consumer claims pending events with `FOR UPDATE SKIP LOCKED`.
- It projects the event into the organisation-scoped notification feed exactly once.
- Replaying the same event does not duplicate the notification.
- A failed delivery is retried with backoff and, after the limit, marked failed.
- The operations dashboard shows the unread count and can mark all as read.

**Automated evidence:** `tests/integration/test_notifications.py::test_outbox_consumer_projects_a_callback_once`.

### 3.8 Unified operations dashboard

**Expected:**

- One shell exposes Queue, Campaigns, Retailers, Inbound caller, Callbacks, Orders, Playbooks, Compliance, Data quality and Audit.
- Queue defaults to callable retailers, with search and language filters.
- A queue row opens the live console with that retailer preselected.
- DNC rows are marked Blocked and cannot start a call.
- Compliance and Data quality label PSTN, GST, consent, inventory and distributor-name gaps honestly.

**Manual check:** open `/admin?tab=queue`, filter the queue, open a Call link, and confirm the live console selects the same retailer.

### 3.9 Language switching

**Trigger:** the retailer says “Can you speak in Telugu?” or writes in another supported script.

**Expected:**

- The server detects the language name or script.
- It switches the LLM and TTS language in the same turn.
- The reply is in the requested language.
- It never says it can only speak Hindi and English.
- STT uses auto-detect, so the next spoken turn can switch again.

**Live evidence:** 2026-12-10 text run switched to Telugu, replied in Telugu, and continued in Telugu. Automated evidence: `tests/unit/test_voice_guards.py::test_language_request_switches_to_a_supported_voice_language`.

### 3.10 Typed interruption and campaigns

**Typed interruption:** a new typed line while the agent is speaking sends `control/stop_audio` from the reader loop before the line is queued. The old sentence is not resumed; the new line becomes the next turn. Live run on 2026-12-10 showed stop_audio followed by a new Telugu answer.

**Campaigns:** create from all callable retailers or the filtered queue; DNC records are excluded; start, pause, resume and close; `next` returns the first queued member; starting a session marks it `calling`, and finishing the session marks it `called` with the outcome. The browser runner auto-advances to the next member after a call ends.

**Automated evidence:** `tests/integration/test_campaigns.py`.

### 3.11 Callback scheduling and busy promise

- “in 2 minutes”, “5 pm”, “17:00”, “after 1 hour” and “tomorrow 10 am” are parsed to a UTC due time.
- The callback scheduler marks due callbacks and emits a `callback.due` alert.
- The inbox shows due state, attempts and **Call now**.
- Starting a call with `callback_id` attaches the session; finishing completes the callback.
- When agents are full, the webhook creates a priority callback in about two minutes and speaks the promise.
- Deduplication prevents repeated busy callbacks for the same retailer within ten minutes.

**Automated evidence:** `tests/integration/test_callbacks_schedule.py`.

### 3.12 Twilio inbound bridge

- `GET /telephony/readiness` reports the token, signature validation, HTTPS webhooks, WSS bridge, active DID and agent pool.
- A registered active DID returns TwiML `<Connect><Stream>` with a signed short-lived media token.
- `call_sessions.provider_call_sid` stores the carrier CallSid; a terminal status callback closes the session with the provider outcome.
- The media adapter paces μ-law frames at 20 ms and drops queued frames on barge-in.
- The local smoke test exercised webhook → TwiML → media WebSocket → greeting TTS → 40 μ-law frames and a completed session on 2026-12-10.
- A live carrier call still requires a Twilio account, public tunnel and Auth Token.

**Automated evidence:** `tests/integration/test_telephony_webhook.py`, `tests/unit/test_telephony.py`. **Manual evidence:** `backend/scripts/telephony_smoke.py`.

## 4. Manual voice matrix

| Language | Voice | Greeting | Identity | Order | Barge-in | Status |
|---|---|---|---|---|---|---|
| Hindi | `hi-IN` | ✅ | ✅ | ✅ | ✅ | Verified 2026-12-09 |
| English | `en-IN` | ✅ | ✅ | ✅ | ✅ | Verified in mixed replies |
| Telugu | `te-IN` | ✅ | partial | partial | partial | Switch + Telugu reply verified 2026-12-10 |
| Gujarati | `gu-IN` | ✅ | ✅ | partial | partial | Verified greeting + identity |
| Tamil | `ta-IN` | ✅ | — | — | — | Configured, not live-verified |
| Marathi | `mr-IN` | ✅ | — | — | — | Configured, not live-verified |
| Kannada | `kn-IN` | ✅ | — | — | — | Configured, not live-verified |
| Malayalam | `ml-IN` | ✅ | — | — | — | Configured, not live-verified |
| Bengali | `bn-IN` | ✅ | — | — | — | Configured, not live-verified |
| Punjabi | `pa-IN` | ✅ | — | — | — | Configured, not live-verified |
| Odia | `od-IN` | ✅ | — | — | — | Configured, not live-verified |

“Configured” means both STT and TTS accept the code and the prompt lists the language, but a live microphone run has not yet confirmed pronunciation and recognition. Assamese is not offered because Bulbul v3 does not synthesise it.

## 5. Pass criteria

A build is demo-ready only when:

- Every P0 case passes or has a documented, accepted gap.
- No case invents a price, GST rate, stock quantity, distributor name or phone number.
- Barge-in stops audio and the agent does not continue the interrupted sentence.
- A second call for an active retailer is rejected; different retailers can run concurrently.
- Confirmed orders persist with audit + outbox; drafts do not masquerade as confirmed.
- A changed order cannot be confirmed from a stale read-back.
- A callback or confirmed order produces exactly one notification, and the dashboard shows it.
- The golden-set JSON validates and the backend suite passes.
- The UI labels the session as browser voice, not PSTN.

## 6. Known gaps in this set

- No automated live-voice harness yet; voice cases depend on a human listener.
- Stock oversell has service validation but no isolated integration fixture.
- SEC-02 and SEC-03 remain manual: WebSocket token expiry and read-only-role admin edits are covered by auth code but not by dedicated cases here.
- Multi-worker concurrency is atomic through PostgreSQL, but there is no load test or fair queue.
- External notification channels (WhatsApp, Slack, email) are not implemented; only the in-app feed exists.
