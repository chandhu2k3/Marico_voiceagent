# Security, Audit and Privacy

- **Status:** Core implemented in Phase 2; operational controls continue in later phases
- **Related decisions:** D-005, D-010, D-012, D-014, D-016, D-018, D-019, D-020

## 1. Authentication and RBAC

The backend is the security boundary. The frontend hides unavailable actions for usability, but it is never the authority.

Implemented roles:

| Role code | Scope |
|---|---|
| `admin` | Organisation configuration, users, audit, outbox visibility |
| `sales_manager` | Organisation and user visibility |
| `sales_operator` | Organisation visibility; future call and order work |
| `distributor` | Organisation visibility; future distributor work |

Implemented permission codes:

- `organization.read`
- `users.read`
- `users.create`
- `audit.read`
- `outbox.read`

Permissions are explicit codes. Roles map to permissions; endpoints require permissions, not role names. Future modules add their own permission codes.

Authentication implementation:

- Argon2id password hashes with a 12-character minimum password policy.
- JWT access tokens with `issuer`, `audience`, `exp`, `iat`, `jti` and a 15-minute default lifetime.
- Opaque refresh tokens, SHA-256 hashed at rest, with a 7-day default lifetime.
- Refresh-token rotation and revocation; replay of an old token is rejected.
- Generic invalid-credentials response to avoid account enumeration.
- No plaintext passwords are stored.

SSO is deferred. The authentication service is independent of domain modules so an enterprise identity provider can be added later.

## 2. Tenant scoping

- Relevant entities carry `organization_id`.
- Queries are scoped server-side from the authenticated principal.
- A client-supplied organisation ID is never trusted.
- Cross-tenant access is treated as a security event.
- The initial deployment has one organisation, but the data model and queries remain tenant-safe.

## 3. Audit log

`audit_events` is append-only.

Each event includes:

- Organisation and actor.
- Action and entity type/ID.
- Before and after values where safe.
- Request ID and correlation ID.
- Timestamp.
- Source IP and user agent where appropriate.
- Reason or comment for sensitive actions.

Critical actions include:

- Campaign approval or material change.
- Campaign run start/pause.
- Suppression changes.
- Order revision, confirmation, invalidation.
- Reservation create/release/expiry.
- OMS submission and acknowledgement.
- Role and permission changes.
- Dataset import and reconciliation.

Application code must not update or delete audit rows. Database permissions or triggers provide a second line of defence.

Implemented Phase 2 audit actions include `auth.login_succeeded`, `auth.login_failed`, `auth.refresh_succeeded` and `user.created`.

## 4. Idempotency

`idempotency_keys` stores:

- Organisation and operation scope.
- Key value.
- Request fingerprint.
- Stored response status and body.
- Creation, completion and expiry time.

There is a unique database constraint on `(organization_id, scope, idempotency_key)`.

Behaviour:

- Same key + same payload + completed response → replay stored response with `Idempotency-Replayed: true`.
- Same key + different payload → `409 idempotency_conflict`.
- Same key currently in progress → `409 idempotency_in_progress`.
- Expired key → treated as new.

Critical mutation endpoints require an `Idempotency-Key` header. Phase 2 applies this to user creation; later order, campaign and OMS mutations reuse the same primitive. Provider webhooks also use provider event IDs for deduplication.

## 5. Outbox and retries

Side effects that must not be lost use an outbox:

- User creation emits `user.created` in the same transaction.
- Future phases add OMS submission, call dispatch, notifications and SLA timer creation.

Outbox rows store event ID, event type, organisation, aggregate, payload, status, attempts, availability time, lock owner and last error. Workers claim pending rows with `FOR UPDATE SKIP LOCKED`, increment attempts, retry with bounded exponential backoff, mark terminal failures and reclaim stale processing rows. Processed events are not claimable again.

## 6. PII minimisation

- Logs never contain full phone numbers, transcripts, secrets or credentials.
- Phone numbers are masked in logs (`+91******1234`).
- Model prompts receive only the fields needed for the current turn.
- Suppression matching may use keyed hashes where plaintext is not required.
- Recordings and transcripts have restricted access and retention limits.
- Data used for evaluation is minimised and access-controlled.

## 7. Recording

Recording is disabled by default. Enabling it requires:

- `CALL_RECORDING_ENABLED=true`.
- `RECORDING_POLICY_APPROVED=true`.
- A documented legal/privacy approval.
- A configured retention period.
- Access controls and audit for playback.

The settings layer rejects an invalid recording configuration at startup.

## 8. Provider security

- Verify webhook signatures before processing.
- Deduplicate webhooks by provider event ID.
- Never trust provider-supplied order or price values without domain validation.
- Keep provider credentials in environment variables or a secret manager.
- Do not commit credentials or dataset contact details.

## 9. Safety controls

- `SYNTHETIC_DATASET_LOCK=true` by default.
- `ALLOW_REAL_CALLS=false` by default.
- Synthetic contacts carry a data-classification flag.
- The telephony dispatcher refuses synthetic contacts in live mode.
- The mock telephony adapter is the only adapter enabled in Phase 1.
- The UI labels simulated OMS and mock adapters explicitly.

## 10. Logging and observability

- Structured logs with request IDs.
- Correlation IDs across API, queue and worker.
- Metrics for calls attempted, eligibility blocks, order conversion, confirmation invalidation, OMS latency and AI tool errors.
- Traces across API → worker → adapter.
- No fabricated metrics. Empty states are shown when data does not exist.
