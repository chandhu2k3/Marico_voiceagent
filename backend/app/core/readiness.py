from __future__ import annotations

import asyncio
from dataclasses import dataclass
from time import perf_counter
from typing import Literal

from fastapi import Request
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

CheckStatus = Literal["ok", "error"]
OverallStatus = Literal["ready", "not_ready"]


@dataclass(frozen=True)
class CheckResult:
    status: CheckStatus
    latency_ms: float
    detail: str | None = None


@dataclass(frozen=True)
class ReadinessReport:
    status: OverallStatus
    checks: dict[str, CheckResult]


class ReadinessChecker:
    """Checks whether required infrastructure is reachable.

    The checker reports dependency reachability only. It does not claim that
    telephony, voice, LLM or OMS providers are configured or live.
    """

    def __init__(self, engine: AsyncEngine, redis: Redis | None) -> None:
        self._engine = engine
        self._redis = redis

    async def check(self) -> ReadinessReport:
        database, cache = await asyncio.gather(
            self._check_database(),
            self._check_redis(),
        )
        checks = {"database": database, "redis": cache}
        overall: OverallStatus = (
            "ready" if all(result.status == "ok" for result in checks.values()) else "not_ready"
        )
        return ReadinessReport(status=overall, checks=checks)

    async def _check_database(self) -> CheckResult:
        started = perf_counter()
        try:
            async with self._engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
        except Exception as exc:  # pragma: no cover - exercised with fakes in tests
            return CheckResult(
                status="error",
                latency_ms=_elapsed_ms(started),
                detail=type(exc).__name__,
            )
        return CheckResult(status="ok", latency_ms=_elapsed_ms(started))

    async def _check_redis(self) -> CheckResult:
        if self._redis is None:
            return CheckResult(status="ok", latency_ms=0.0, detail="disabled")
        started = perf_counter()
        try:
            pong = await self._redis.ping()
            if not pong:
                return CheckResult(
                    status="error",
                    latency_ms=_elapsed_ms(started),
                    detail="Redis ping returned false",
                )
        except Exception as exc:  # pragma: no cover - exercised with fakes in tests
            return CheckResult(
                status="error",
                latency_ms=_elapsed_ms(started),
                detail=type(exc).__name__,
            )
        return CheckResult(status="ok", latency_ms=_elapsed_ms(started))


def _elapsed_ms(started: float) -> float:
    return round((perf_counter() - started) * 1000, 2)


def get_readiness_checker(request: Request) -> ReadinessChecker:
    checker = getattr(request.app.state, "readiness_checker", None)
    if not isinstance(checker, ReadinessChecker):
        msg = "Readiness checker is not configured"
        raise RuntimeError(msg)
    return checker
