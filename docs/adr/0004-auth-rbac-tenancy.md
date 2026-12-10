# ADR 0004 — Local authentication, permission-based RBAC and tenant scoping

- **Status:** Accepted
- **Date:** 2026-12-09
- **Decision log:** D-018, D-019

## Context

Phase 2 needs authenticated, tenant-safe access before any business module is built. SSO is not yet selected. The frontend must not be the authorisation boundary.

## Decision

Use local authentication with Argon2id password hashes, short-lived JWT access tokens and opaque, hashed, rotating refresh tokens. Authorise endpoints with explicit permission codes. Assign permissions to organisation-owned roles. Scope every tenant-owned query from the server-authenticated principal and reject client-supplied organisation IDs.

## Consequences

- Authentication is usable without an identity provider.
- Password and token handling have a testable local baseline.
- SSO can replace the authentication service later without changing domain permissions.
- Role and permission data are organisation-scoped; permissions remain global reference data.
- Cross-tenant access tests are mandatory for new tenant-owned endpoints.
