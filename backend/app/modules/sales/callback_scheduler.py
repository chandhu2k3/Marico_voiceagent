from __future__ import annotations

import asyncio
import contextlib

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.modules.sales import service

logger = structlog.get_logger(__name__)


async def run_once(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    settings: Settings,
) -> int:
    del settings
    async with session_factory() as session:
        marked = await service.mark_due_callbacks(session)
        await session.commit()
        if marked:
            logger.info("callbacks_marked_due", count=marked)
        return marked


async def run_forever(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    settings: Settings,
    stop_event: asyncio.Event,
) -> None:
    while not stop_event.is_set():
        try:
            await run_once(session_factory, settings=settings)
        except Exception as exc:
            logger.warning("callback_scheduler_error", error=str(exc))
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(
                stop_event.wait(), timeout=settings.callback_scheduler_interval_seconds
            )
