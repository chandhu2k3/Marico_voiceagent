# ADR 0003 — Revisioned orders and evidence-backed confirmation

- **Status:** Accepted
- **Date:** 2026-12-09
- **Decision log:** D-012, D-006

## Context

An order must require explicit retailer confirmation of the latest complete summary. Any subsequent change invalidates the confirmation. Retailer confirmation and OMS acknowledgement are separate events. A mutable order row cannot reliably prove which summary the retailer confirmed.

## Decision

Model orders as a stable header plus immutable revisions. Each revision has a canonical summary payload and hash. A confirmation binds to a revision ID, summary hash, transcript turn and timestamp. A new revision invalidates prior confirmation. OMS submission and acknowledgement are separate records and statuses.

## Consequences

- Confirmation evidence is reproducible and auditable.
- Duplicate or stale confirmations are rejected deterministically.
- Storage grows with revisions, which is acceptable and necessary for audit.
- The API and UI must always display the current revision and its confirmation state.
