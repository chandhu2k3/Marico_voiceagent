# ADR 0005 — Database idempotency and transactional outbox

- **Status:** Accepted
- **Date:** 2026-12-09
- **Decision log:** D-020

## Context

Critical actions must tolerate retries and concurrency without duplicate writes or lost side effects. A client retry must not create two users, orders or OMS submissions. External-event handling must be claimable, retryable and idempotent.

## Decision

Persist idempotency keys with an organisation, operation scope, request fingerprint and stored response. Enforce uniqueness in PostgreSQL and distinguish replay, conflict and in-progress states. Commit business mutations and outbox events in the same transaction. Claim outbox rows with `FOR UPDATE SKIP LOCKED`, track attempts, retry with bounded backoff, and reclaim stale processing rows.

## Consequences

- Duplicate client retries return a stable response.
- Conflicting key reuse is rejected rather than silently overwritten.
- Side effects are not lost if the API process fails after commit.
- Outbox consumers must be idempotent because a worker can retry after an ambiguous failure.
- The implementation adds database tables and service code, but no new infrastructure dependency.
