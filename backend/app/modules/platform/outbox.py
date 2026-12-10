from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.platform.models import OutboxEvent


async def enqueue(
    session: AsyncSession,
    *,
    organization_id: UUID,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str | None,
    payload: dict[str, Any],
) -> OutboxEvent:
    event = OutboxEvent(
        organization_id=organization_id,
        event_id=uuid4(),
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload=payload,
    )
    session.add(event)
    await session.flush()
    return event


async def claim_batch(
    session: AsyncSession,
    *,
    worker_id: str,
    limit: int = 10,
) -> list[OutboxEvent]:
    # Use the database clock so a small app/DB clock skew cannot hide a
    # freshly enqueued event whose available_at was set by now().
    now = await session.scalar(select(func.now()))
    assert now is not None
    result = await session.scalars(
        select(OutboxEvent)
        .where(
            OutboxEvent.status == "pending",
            OutboxEvent.available_at <= now,
        )
        .order_by(OutboxEvent.available_at, OutboxEvent.created_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    events = list(result.all())
    for event in events:
        event.status = "processing"
        event.attempts += 1
        event.locked_by = worker_id
        event.locked_at = now
    await session.flush()
    return events


async def mark_processed(session: AsyncSession, *, event: OutboxEvent) -> None:
    event.status = "processed"
    event.processed_at = datetime.now(UTC)
    event.locked_by = None
    event.locked_at = None
    event.last_error = None
    await session.flush()


async def mark_failed(
    session: AsyncSession,
    *,
    settings: Settings,
    event: OutboxEvent,
    error: str,
) -> None:
    event.last_error = error[:4000]
    event.locked_by = None
    event.locked_at = None
    if event.attempts >= settings.outbox_max_attempts:
        event.status = "failed"
        await session.flush()
        return

    delay_seconds = settings.outbox_retry_base_seconds * (2 ** max(0, event.attempts - 1))
    event.status = "pending"
    event.available_at = datetime.now(UTC) + timedelta(seconds=min(delay_seconds, 3600))
    await session.flush()


async def reclaim_stale(
    session: AsyncSession,
    *,
    older_than_seconds: int = 300,
) -> int:
    cutoff = datetime.now(UTC) - timedelta(seconds=older_than_seconds)
    result = await session.scalars(
        select(OutboxEvent)
        .where(
            OutboxEvent.status == "processing",
            OutboxEvent.locked_at.is_not(None),
            OutboxEvent.locked_at < cutoff,
        )
        .with_for_update(skip_locked=True)
    )
    events = list(result.all())
    for event in events:
        event.status = "pending"
        event.locked_by = None
        event.locked_at = None
        event.last_error = "Reclaimed after worker timeout"
    await session.flush()
    return len(events)
