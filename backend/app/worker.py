from __future__ import annotations

import asyncio
import contextlib
import signal

import structlog
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import get_settings
from app.core.db import create_engine
from app.core.logging import configure_logging
from app.core.redis import create_redis
from app.modules.platform.outbox_consumer import run_forever as run_outbox_consumer
from app.modules.sales.callback_scheduler import run_forever as run_callback_scheduler

logger = structlog.get_logger(__name__)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings)

    engine = create_engine(settings)
    redis = create_redis(settings)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    stop = asyncio.Event()

    def request_stop(*_: object) -> None:
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError, RuntimeError):
            asyncio.get_running_loop().add_signal_handler(sig, request_stop)

    tasks = [
        asyncio.create_task(
            run_outbox_consumer(
                session_factory,
                settings=settings,
                stop_event=stop,
                worker_id="worker",
            )
        ),
        asyncio.create_task(
            run_callback_scheduler(
                session_factory,
                settings=settings,
                stop_event=stop,
            )
        ),
    ]
    logger.info("background_worker_started")
    try:
        await stop.wait()
    except KeyboardInterrupt:
        stop.set()
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        await redis.aclose()
        await engine.dispose()
        logger.info("background_worker_stopped")


if __name__ == "__main__":
    asyncio.run(main())
