# Call Lifecycle

- **Status:** Design approved; implementation begins in Phase 5–6
- **Related decisions:** D-002, D-003, D-004, D-013, D-016

## 1. Call state machine

```text
queued
  → eligibility_checked
  → dialing
  → ringing
  → connected
  → wrap_up
  → completed
```

Failure and interruption paths:

```text
eligibility_checked → blocked
dialing → failed
ringing → no_answer | busy | rejected
connected → transferred | dropped | failed
wrap_up → completed | callback_created | complaint_created
```

The call state is separate from the order state. A call can end without an order. An order may continue into OMS submission after the call ends.

## 2. Pre-call eligibility

The eligibility service evaluates at least:

| Check | Rule |
|---|---|
| Campaign approval | Campaign must be `approved` and its approval snapshot must still match. |
| Campaign run | Campaign run must be active. |
| Audience membership | Retailer must be in the audience snapshot. |
| Suppression | No active global, organisation, retailer or phone-level suppression entry. |
| Consent | Required consent must be present and unexpired. |
| Wrong-retailer flag | Retailer/contact must not be marked wrong-retailer. |
| Quiet hours | Local time must be outside configured quiet hours. |
| Frequency cap | Attempts in the rolling window must be below the configured limit. |
| Duplicate attempt | No active call or recent successful attempt for the same campaign/retailer. |
| Callback block | No active callback that blocks outbound dialing. |
| Synthetic data | Contact must not be flagged as synthetic when live dialing is enabled. |

The result is persisted, including the reasons for exclusion. The suppression check is repeated immediately before the adapter is invoked; it is not trusted from audience-build time.

## 3. Media and realtime path

```text
Telephony media stream
  → TelephonyAdapter normalisation
  → realtime gateway
  → VoiceAdapter (cascaded or speech-to-speech)
  → LLM tool calls
  → domain services
  → transcript and event persistence
```

The gateway is responsible for:

- Audio format conversion and resampling.
- Voice activity detection and barge-in.
- DTMF handling where the provider supports it.
- Session timeouts and disconnect handling.
- Backpressure and bounded buffers.
- Emitting normalised events to the API/queue.

It must not duplicate order, pricing or inventory rules. Those rules live in domain services and tools.

## 4. AI tool boundary

The LLM can request tools such as:

- `get_retailer_profile`
- `get_retailer_preferences`
- `resolve_product`
- `get_distributor_inventory`
- `get_billing_price`
- `record_shelf_stock`
- `create_order_revision`
- `request_clarification`
- `record_callback`
- `record_complaint`
- `request_order_confirmation`
- `escalate_to_human`

Each tool is typed, authorised from the call context and audited. The LLM cannot directly set a price, mark stock available or create a confirmed order.

## 5. Confirmation and evidence

For an order, the voice flow must:

1. Resolve ambiguity in product, pack, unit and quantity.
2. Validate against the mapped distributor snapshot.
3. Generate a deterministic summary from the order revision.
4. Read back the complete summary.
5. Obtain explicit confirmation.
6. Persist the transcript turn, summary hash, timestamp and channel evidence.

If the retailer changes any item after confirmation, a new revision is created and the previous confirmation is invalidated. DTMF can be used as a fallback where the provider supports it, but the confirmation must still bind to the latest summary hash.

## 6. Dispositions and follow-up

Every call attempt ends with a disposition:

- Order captured
- No order
- Callback requested
- Complaint
- Wrong retailer
- Refused
- Language switch
- Stock-out
- No answer / busy / failed
- Escalated to human

Callbacks and complaints create queue records with configurable SLA timers. Defaults are prototype defaults and must be labelled as such.

## 7. Safety and failure behavior

- If the AI or voice provider is unavailable, the system must not pretend the call succeeded. It should create a callback or escalate.
- If suppression changes after a dial is queued but before the adapter call, the dial must be aborted.
- If the retailer asks to stop, the call must end and a suppression/opt-out record must be created where appropriate.
- If the wrong retailer answers, do not disclose account details; record a wrong-retailer disposition and escalate.
- If the retailer switches language, update the session language where supported or escalate safely.
- If the product or pack is ambiguous, ask; do not guess.
- If stock is unavailable, record a stock-out and offer a callback or alternative only from configured data.
