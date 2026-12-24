from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.db import create_engine
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.rate_limit import FixedWindowLimiter, RateLimitMiddleware
from app.core.readiness import ReadinessChecker
from app.core.redis import create_redis
from app.modules.platform.outbox_consumer import run_forever
from app.modules.sales.callback_scheduler import run_forever as run_callback_scheduler
from app.schemas.health import ServiceInfo

settings = get_settings()
configure_logging(settings)
logger = structlog.get_logger(__name__)


def create_app(app_settings: Settings | None = None) -> FastAPI:
    current = app_settings or settings

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(current)
        redis: Redis | None = create_redis(current) if current.redis_enabled else None

        app.state.settings = current
        app.state.db_engine = engine
        app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
        app.state.redis = redis
        app.state.readiness_checker = ReadinessChecker(engine=engine, redis=redis)

        consumer_stop = asyncio.Event()
        consumer_task: asyncio.Task[None] | None = None
        if (
            current.outbox_consumer_enabled
            and current.background_jobs_in_api
            and current.app_env != "test"
        ):
            consumer_task = asyncio.create_task(
                run_forever(
                    app.state.session_factory,
                    settings=current,
                    stop_event=consumer_stop,
                    worker_id=f"api-{current.app_env}",
                )
            )
            logger.info(
                "outbox_consumer_started", interval_seconds=current.outbox_consumer_interval_seconds
            )

        callback_stop = asyncio.Event()
        callback_task: asyncio.Task[None] | None = None
        if (
            current.callback_scheduler_enabled
            and current.background_jobs_in_api
            and current.app_env != "test"
        ):
            callback_task = asyncio.create_task(
                run_callback_scheduler(
                    app.state.session_factory,
                    settings=current,
                    stop_event=callback_stop,
                )
            )
            logger.info(
                "callback_scheduler_started",
                interval_seconds=current.callback_scheduler_interval_seconds,
            )

        logger.info(
            "application_started",
            environment=current.app_env,
            version=current.app_version,
            synthetic_dataset_lock=current.synthetic_dataset_lock,
            allow_real_calls=current.allow_real_calls,
            call_recording_enabled=current.call_recording_enabled,
        )

        try:
            yield
        finally:
            consumer_stop.set()
            callback_stop.set()
            if consumer_task is not None:
                consumer_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await consumer_task
            if callback_task is not None:
                callback_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await callback_task
            if redis is not None:
                await redis.aclose()
            await engine.dispose()
            logger.info("application_stopped")

    application = FastAPI(
        title=current.app_name,
        version=current.app_version,
        description=(
            "MARICO Intelligent Sales OS API. Phase 1 exposes health and "
            "service metadata only. No live telephony, voice, LLM or OMS "
            "integration is enabled."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
        openapi_tags=[
            {
                "name": "health",
                "description": "Liveness, readiness and runtime safety mode.",
            }
        ],
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=current.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID", "X-Process-Time-Ms"],
    )
    application.add_middleware(RequestContextMiddleware)
    if current.rate_limit_enabled and current.app_env != "test":
        application.add_middleware(
            RateLimitMiddleware,
            settings=current,
            limiter=FixedWindowLimiter(
                redis_getter=lambda: getattr(application.state, "redis", None)
            ),
        )

    register_exception_handlers(application)
    application.include_router(api_router, prefix=current.api_prefix)

    @application.get("/metrics", include_in_schema=False)
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @application.get(
        "/",
        response_model=ServiceInfo,
        include_in_schema=False,
        summary="Service metadata",
    )
    async def service_info() -> ServiceInfo:
        return ServiceInfo(
            service=current.app_name,
            version=current.app_version,
            environment=current.app_env,
            docs_url="/docs",
            openapi_url="/openapi.json",
            health_live_url=f"{current.api_prefix}/health/live",
            health_ready_url=f"{current.api_prefix}/health/ready",
        )

    return application


app = create_app()
