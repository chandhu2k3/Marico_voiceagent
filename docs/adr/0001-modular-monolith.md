# ADR 0001 — Modular monolith with independent workers and realtime gateway

- **Status:** Accepted
- **Date:** 2026-12-09
- **Decision log:** D-015

## Context

The platform has transactional sales rules, background campaign work and low-latency realtime voice. A premature microservice split would create distributed transactions around orders, confirmations, inventory and audit before the domain boundaries are proven.

## Decision

Start with one backend codebase and one PostgreSQL database. Deploy the API, Celery workers and realtime voice gateway as separate processes with separate scaling and failure characteristics. Keep provider integrations behind adapters.

## Consequences

- Transactional consistency is straightforward in Phase 1–8.
- Module boundaries must be enforced in code and reviewed.
- The realtime gateway cannot bypass domain services; it must call the same tools and services as the API.
- A future service split is possible along module boundaries without changing the external provider contracts.
