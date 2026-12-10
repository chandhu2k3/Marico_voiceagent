from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    """Create the async SQLAlchemy engine.

    No connection is opened here. Readiness checks and database dependencies
    open connections lazily, which keeps application import and tests fast.
    """

    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=settings.database_pool_size,
        max_overflow=0,
        pool_timeout=settings.database_connect_timeout_seconds,
        connect_args={"timeout": settings.database_connect_timeout_seconds},
        echo=settings.database_echo,
    )
