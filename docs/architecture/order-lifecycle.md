# Order Lifecycle

- **Status:** Design approved; implementation begins in Phase 7
- **Related decisions:** D-006, D-007, D-008, D-009, D-011, D-012

## 1. Order states

```text
draft
  → pending_confirmation
  → confirmed
  → submitted
  → acknowledged
```

Alternative outcomes:

```text
draft → abandoned
pending_confirmation → changed → new revision → pending_confirmation
confirmed → invalidated → pending_confirmation
submitted → submission_failed → retry | escalate
submitted → rejected_by_oms
acknowledged → cancelled_by_oms
```

Retailer confirmation and OMS acknowledgement are separate status dimensions. An OMS acknowledgement never substitutes for retailer confirmation.

## 2. Revision model

An order is a stable header with a current revision pointer.

Each revision contains:

- Immutable line items.
- Product and pack identifiers.
- Quantity and unit.
- Distributor billing price used for the calculation.
- Price source.
- Totals.
- Canonical summary payload.
- Summary hash.
- Creator and creation time.
- Reason for the revision.

Any material change creates a new revision. The previous revision remains readable for audit. A confirmation binds to a specific revision and summary hash.

## 3. Product and pack resolution

1. Match against configured products and packs.
2. If multiple matches remain, ask a clarification question.
3. If a pack conversion is not explicitly configured, do not infer it.
4. If a requested unit is unsupported, ask for clarification.
5. Never invent availability, discounts or retailer preferences.

## 4. Quantity validation

Requested quantity is validated against the mapped distributor's inventory snapshot.

```text
available = snapshot_available_quantity - active_soft_reservations
requested <= available
```

The prototype adds a soft reservation ledger with:

- Atomic validation and insert.
- Idempotency key.
- TTL.
- Explicit release.
- Expiry cleanup.
- Reconciliation report.

This is **not** a real distributor stock hold. The UI and API must label it as a prototype reservation. A real reservation requires a future distributor integration contract.

## 5. Pricing

- Order calculations use `Distributor_Billing_Price_INR`.
- MRP is displayed as reference only.
- No discount, scheme or promotional price is invented.
- Tax treatment is configurable and currently unresolved for GST inclusion/exclusion.
- The selected price and its source are snapshotted on the order revision.

## 6. Confirmation

The complete summary is read back to the retailer and confirmed explicitly.

Stored evidence:

- Order revision ID.
- Canonical summary hash.
- Transcript turn ID and text.
- Timestamp.
- Confirmation channel (voice/DTMF).
- Actor/session identifiers.

Deterministic validation checks:

- The revision is the latest revision.
- The summary hash matches.
- The confirmation occurred after the read-back.
- No later modification exists.
- The confirmation was not already used for a different revision.

## 7. OMS submission

```text
confirmed revision
  → idempotent submission request
  → simulated OMS
  → submitted_pending_ack | submission_failed
  → acknowledgement event
  → acknowledged | rejected
```

Rules:

- Submission is idempotent by order revision and idempotency key.
- A retry must not create a duplicate order in the OMS.
- A submission failure is visible and retryable.
- An acknowledgement is stored as a separate event.
- The simulated adapter is clearly marked as simulated in every response and UI surface.
- No live Marico system is implied.

## 8. Shelf stock

Shelf stock is captured from the retailer during the call:

- Reported quantity.
- Reported unit.
- Observation timestamp.
- Call attempt and transcript evidence.
- Confidence or clarification notes.

Purchase history may be used to suggest products, but it is never presented as shelf stock. No box-to-piece conversion is inferred without configuration.

## 9. Audit and idempotency

Every critical order action is auditable:

- Revision creation.
- Confirmation.
- Confirmation invalidation.
- Reservation creation/release/expiry.
- Submission.
- Acknowledgement.
- Cancellation.

Every mutating request that can create or change an order requires an idempotency key. Replaying the same key with the same payload returns the stored result; reusing it with a different payload is rejected.
