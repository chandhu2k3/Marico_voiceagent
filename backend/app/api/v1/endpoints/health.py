from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_app_settings
from app.core.config import Settings
from app.core.readiness import (
    ReadinessChecker,
    ReadinessReport,
    get_readiness_checker,
)
from app.schemas.health import (
    DependencyCheck,
    HealthLive,
    HealthReady,
    RuntimeMode,
)

router = APIRouter(prefix="/health", tags=["health"])


def _runtime_mode(settings: Settings) -> RuntimeMode:
    return RuntimeMode(
        synthetic_dataset_lock=settings.synthetic_dataset_lock,
        allow_real_calls=settings.allow_real_calls,
        call_recording_enabled=settings.call_recording_enabled,
        telephony_adapter=settings.telephony_adapter,
        voice_adapter=settings.voice_adapter,
        llm_adapter=settings.llm_adapter,
        oms_adapter=settings.oms_adapter,
        storage_adapter=settings.storage_adapter,
    )


@router.get(
    "/live",
    response_model=HealthLive,
    summary="Liveness probe",
    description=(
        "Reports that the API process can serve requests. It does not check "
        "PostgreSQL, Redis or any external provider."
    ),
)
async def liveness(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> HealthLive:
    return HealthLive(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timezone=settings.default_timezone,
        mode=_runtime_mode(settings),
    )


@router.get(
    "/ready",
    response_model=HealthReady,
    summary="Readiness probe",
    description=(
        "Checks PostgreSQL and Redis reachability. External telephony, voice, "
        "LLM and OMS providers are intentionally not checked here."
    ),
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": HealthReady,
            "description": "One or more required dependencies are unavailable.",
        }
    },
)
async def readiness(
    response: Response,
    checker: Annotated[ReadinessChecker, Depends(get_readiness_checker)],
) -> HealthReady:
    report: ReadinessReport = await checker.check()
    if report.status != "ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthReady(
        status=report.status,
        checked_at=datetime.now(UTC),
        checks={
            name: DependencyCheck(
                status=result.status,
                latency_ms=result.latency_ms,
                detail=result.detail,
            )
            for name, result in report.checks.items()
        },
    )
