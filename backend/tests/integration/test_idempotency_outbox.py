from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.identity.models import Organization, User
from app.modules.platform import outbox
from app.modules.platform.idempotency import payload_hash
from app.modules.platform.models import IdempotencyKey, OutboxEvent
from tests.integration.conftest import login

USER_PASSWORD = "OperatorPassphrase!2026"


def _payload(email: str = "operator-audit@marico-demo.com") -> dict[str, object]:
    return {
        "email": email,
        "full_name": "Audit Operator",
        "password": USER_PASSWORD,
        "role_codes": ["sales_operator"],
        "is_active": True,
    }


async def test_user_creation_is_audited_outboxed_and_idempotent(
    client: TestClient,
    db_session: AsyncSession,
    seeded_admin: tuple[Organization, User],
) -> None:
    organization, admin = seeded_admin
    headers = login(client)
    payload = _payload()

    created = client.post(
        "/api/v1/admin/users",
        json=payload,
        headers={**headers, "Idempotency-Key": "audit-create-1"},
    )
    assert created.status_code == 201, created.text
    created_body = created.json()

    replay = client.post(
        "/api/v1/admin/users",
        json=payload,
        headers={**headers, "Idempotency-Key": "audit-create-1"},
    )
    assert replay.status_code == 201
    assert replay.headers["Idempotency-Replayed"] == "true"
    assert replay.json() == created_body

    conflict = client.post(
        "/api/v1/admin/users",
        json={**payload, "full_name": "Changed Name"},
        headers={**headers, "Idempotency-Key": "audit-create-1"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "idempotency_conflict"

    missing_key = client.post(
        "/api/v1/admin/users", json=_payload("no-key@marico-demo.com"), headers=headers
    )
    assert missing_key.status_code == 400
    assert missing_key.json()["error"]["code"] == "idempotency_key_required"

    outbox_response = client.get("/api/v1/admin/outbox-events", headers=headers)
    assert outbox_response.status_code == 200
    events = outbox_response.json()
    assert len(events) == 1
    assert events[0]["event_type"] == "user.created"
    assert events[0]["aggregate_id"] == created_body["id"]
    assert events[0]["status"] == "pending"

    audit_response = client.get(
        "/api/v1/audit/events?action=user.created",
        headers=headers,
    )
    assert audit_response.status_code == 200
    audits = audit_response.json()
    assert len(audits) == 1
    assert audits[0]["actor_user_id"] == str(admin.id)
    assert audits[0]["organization_id"] == str(organization.id)
    assert audits[0]["entity_id"] == created_body["id"]
    assert audits[0]["request_id"]

    idem_count = await db_session.scalar(select(func.count()).select_from(IdempotencyKey))
    assert idem_count == 1
    outbox_count = await db_session.scalar(select(func.count()).select_from(OutboxEvent))
    assert outbox_count == 1


async def test_failed_mutation_rolls_back_idempotency_and_outbox(
    client: TestClient,
    db_session: AsyncSession,
    seeded_admin: tuple[Organization, User],
) -> None:
    headers = login(client)
    first = client.post(
        "/api/v1/admin/users",
        json=_payload("duplicate@marico-demo.com"),
        headers={**headers, "Idempotency-Key": "duplicate-first"},
    )
    assert first.status_code == 201, first.text

    outbox_before = await db_session.scalar(select(func.count()).select_from(OutboxEvent))
    idem_before = await db_session.scalar(select(func.count()).select_from(IdempotencyKey))

    duplicate = client.post(
        "/api/v1/admin/users",
        json=_payload("duplicate@marico-demo.com"),
        headers={**headers, "Idempotency-Key": "duplicate-second"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "email_conflict"

    outbox_after = await db_session.scalar(select(func.count()).select_from(OutboxEvent))
    idem_after = await db_session.scalar(select(func.count()).select_from(IdempotencyKey))
    assert outbox_after == outbox_before
    assert idem_after == idem_before

    rejected_key = await db_session.scalar(
        select(IdempotencyKey).where(IdempotencyKey.idempotency_key == "duplicate-second")
    )
    assert rejected_key is None


async def test_in_progress_idempotency_key_is_rejected(
    client: TestClient,
    db_session: AsyncSession,
    seeded_admin: tuple[Organization, User],
) -> None:
    organization, _ = seeded_admin
    headers = login(client)
    payload = _payload("in-progress@marico-demo.com")
    now = datetime.now(UTC)

    db_session.add(
        IdempotencyKey(
            organization_id=organization.id,
            scope="admin.users.create",
            idempotency_key="in-progress-key",
            request_hash=payload_hash(payload),
            expires_at=now + timedelta(hours=1),
        )
    )
    await db_session.commit()

    response = client.post(
        "/api/v1/admin/users",
        json=payload,
        headers={**headers, "Idempotency-Key": "in-progress-key"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "idempotency_in_progress"


async def test_outbox_claim_retry_process_and_reclaim(
    db_session: AsyncSession,
    app_settings: Settings,
    seeded_admin: tuple[Organization, User],
) -> None:
    organization, admin = seeded_admin

    event = await outbox.enqueue(
        db_session,
        organization_id=organization.id,
        event_type="test.event",
        aggregate_type="test",
        aggregate_id=str(uuid4()),
        payload={"ok": True},
    )
    await db_session.commit()

    claimed = await outbox.claim_batch(db_session, worker_id="worker-1", limit=10)
    assert [item.id for item in claimed] == [event.id]
    assert event.status == "processing"
    assert event.attempts == 1
    assert event.locked_by == "worker-1"
    await db_session.commit()

    await outbox.mark_failed(
        db_session,
        settings=app_settings,
        event=event,
        error="temporary failure",
    )
    await db_session.commit()
    assert event.status == "pending"
    assert event.last_error == "temporary failure"
    assert event.available_at > datetime.now(UTC)

    event.available_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()

    claimed_again = await outbox.claim_batch(db_session, worker_id="worker-2", limit=10)
    assert [item.id for item in claimed_again] == [event.id]
    assert event.attempts == 2
    await db_session.commit()

    await outbox.mark_processed(db_session, event=event)
    await db_session.commit()
    assert event.status == "processed"
    assert event.processed_at is not None

    nothing_left = await outbox.claim_batch(db_session, worker_id="worker-3", limit=10)
    assert nothing_left == []

    stale = await outbox.enqueue(
        db_session,
        organization_id=organization.id,
        event_type="test.stale",
        aggregate_type="test",
        aggregate_id=str(admin.id),
        payload={"ok": True},
    )
    await db_session.commit()
    await outbox.claim_batch(db_session, worker_id="worker-stale", limit=10)
    stale.locked_at = datetime.now(UTC) - timedelta(seconds=600)
    await db_session.commit()

    reclaimed = await outbox.reclaim_stale(db_session, older_than_seconds=300)
    await db_session.commit()
    assert reclaimed == 1
    assert stale.status == "pending"
    assert stale.last_error == "Reclaimed after worker timeout"
