from __future__ import annotations

import asyncio
import contextlib
import uuid

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.modules.platform import outbox
from app.modules.platform.notifications import deliver_event

logger = structlog.get_logger(__name__)

BATCH_SIZE = 20


async def run_once(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    settings: Settings,
    worker_id: str | None = None,
) -> int:
    """Claim and deliver one batch of outbox events.

    Returns how many events were claimed. Safe to call repeatedly; the outbox
    claim uses ``FOR UPDATE SKIP LOCKED`` and delivery is idempotent per event.
    """

    worker = worker_id or f"outbox-{uuid.uuid4().hex[:8]}"
    async with session_factory() as session:
        await outbox.reclaim_stale(
            session,
            older_than_seconds=settings.outbox_reclaim_after_seconds,
        )
        events = await outbox.claim_batch(session, worker_id=worker, limit=BATCH_SIZE)
        delivered = 0
        for event in events:
            try:
                async with session.begin_nested():
                    await deliver_event(session, event=event)
                    await outbox.mark_processed(session, event=event)
                delivered += 1
            except Exception as exc:
                logger.warning(
                    "outbox_delivery_failed",
                    event_id=str(event.event_id),
                    event_type=event.event_type,
                    error=str(exc),
                )
                await outbox.mark_failed(
                    session,
                    settings=settings,
                    event=event,
                    error=str(exc),
                )
        await session.commit()
        if events:
            logger.info("outbox_batch_processed", claimed=len(events), delivered=delivered)
        return len(events)


async def run_forever(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    settings: Settings,
    stop_event: asyncio.Event,
    worker_id: str | None = None,
) -> None:
    interval = settings.outbox_consumer_interval_seconds
    while not stop_event.is_set():
        try:
            await run_once(session_factory, settings=settings, worker_id=worker_id)
        except Exception as exc:
            logger.warning("outbox_consumer_error", error=str(exc))
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
