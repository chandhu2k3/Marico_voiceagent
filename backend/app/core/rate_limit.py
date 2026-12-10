from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

import structlog
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

logger = structlog.get_logger(__name__)


@dataclass
class _MemoryWindow:
    started_at: float
    count: int


@dataclass
class FixedWindowLimiter:
    """Small fixed-window limiter with Redis and in-process fallback.

    Redis is shared across API workers; the in-process map is only a fallback
    for local development or a Redis outage. A limiter outage should not take
    the API down, so Redis errors fail open and are logged.
    """

    redis_getter: Any = None
    _memory: dict[str, _MemoryWindow] = field(default_factory=dict)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def hit(self, key: str, *, limit: int, window_seconds: int) -> tuple[bool, int]:
        if limit <= 0:
            return True, 0
        redis = self.redis_getter() if self.redis_getter else None
        if redis is not None:
            try:
                count = int(await redis.incr(key))
                if count == 1:
                    await redis.expire(key, window_seconds)
                ttl = int(await redis.ttl(key))
                return count <= limit, max(ttl, 0)
            except Exception as exc:
                logger.warning("rate_limit_redis_error", error=str(exc))

        now = time.monotonic()
        async with self._lock:
            current = self._memory.get(key)
            if current is None or now - current.started_at >= window_seconds:
                current = _MemoryWindow(started_at=now, count=0)
                self._memory[key] = current
            current.count += 1
            retry_after = max(1, int(window_seconds - (now - current.started_at)))
            return current.count <= limit, retry_after


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Any, *, settings: Any, limiter: FixedWindowLimiter) -> None:
        super().__init__(app)
        self.settings = settings
        self.limiter = limiter

    def _limit_for(self, path: str) -> tuple[int, int]:
        window = self.settings.rate_limit_window_seconds
        if path == "/api/v1/auth/login":
            return self.settings.rate_limit_login_per_minute, window
        if path.startswith("/api/v1/telephony/twilio/"):
            return self.settings.rate_limit_webhook_per_minute, window
        return self.settings.rate_limit_api_per_minute, window

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not self.settings.rate_limit_enabled:
            return await call_next(request)
        path = request.url.path
        if path.startswith("/api/v1/health") or path in {"/metrics", "/docs", "/openapi.json"}:
            return await call_next(request)
        if not path.startswith("/api/v1/"):
            return await call_next(request)

        limit, window = self._limit_for(path)
        client = request.client.host if request.client else "unknown"
        category = (
            "login" if path == "/api/v1/auth/login" else "webhook" if "twilio" in path else "api"
        )
        allowed, retry_after = await self.limiter.hit(
            f"ratelimit:{category}:{client}", limit=limit, window_seconds=window
        )
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": "Too many requests. Try again shortly.",
                    }
                },
                headers={"Retry-After": str(retry_after)},
            )
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        return response
