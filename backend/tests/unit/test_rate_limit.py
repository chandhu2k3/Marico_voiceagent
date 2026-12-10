from __future__ import annotations

from app.core.rate_limit import FixedWindowLimiter


async def test_memory_limiter_blocks_after_the_limit() -> None:
    limiter = FixedWindowLimiter()
    assert await limiter.hit("k", limit=2, window_seconds=60) == (True, 60)
    assert await limiter.hit("k", limit=2, window_seconds=60) == (True, 60)
    allowed, retry_after = await limiter.hit("k", limit=2, window_seconds=60)
    assert allowed is False
    assert retry_after > 0


async def test_memory_limiter_does_not_share_keys() -> None:
    limiter = FixedWindowLimiter()
    assert (await limiter.hit("a", limit=1, window_seconds=60))[0] is True
    assert (await limiter.hit("b", limit=1, window_seconds=60))[0] is True
