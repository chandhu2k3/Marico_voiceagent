# ADR 0002 — Provider adapters for telephony, voice, LLM, OMS and storage

- **Status:** Accepted
- **Date:** 2026-12-09
- **Decision log:** D-002, D-003, D-005, D-006

## Context

The product must support real telephone calls and realtime AI voice, but no provider has been selected or compliance-reviewed. Live integrations must not be implied before they are configured and tested.

## Decision

Define typed adapter interfaces and normalise provider payloads into internal events. Ship with mock/simulated adapters by default. Keep provider-specific code in adapter packages and select implementations through environment configuration.

## Consequences

- Development and CI run without external accounts.
- Provider selection can happen later without changing domain code.
- Each adapter needs contract tests.
- The UI must label simulated integrations explicitly.
- A live adapter is enabled only by explicit configuration and a reviewed readiness checklist.
