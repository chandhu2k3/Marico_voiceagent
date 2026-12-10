from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.integration.conftest import TEST_REDIS_URL


async def test_readiness_against_real_postgres_and_redis(client: TestClient) -> None:
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"]["status"] == "ok"
    assert body["checks"]["redis"]["status"] == "ok"


async def test_redis_roundtrip() -> None:
    redis = Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    try:
        await redis.set("marico:test:key", "ok", ex=30)
        assert await redis.get("marico:test:key") == "ok"
        await redis.delete("marico:test:key")
    finally:
        await redis.aclose()


async def test_alembic_schema_is_at_head(db_session: AsyncSession) -> None:
    backend_root = Path(__file__).resolve().parents[2]
    config = Config(str(backend_root / "alembic.ini"))
    script = ScriptDirectory.from_config(config)
    head = script.get_current_head()

    version = await db_session.scalar(text("SELECT version_num FROM alembic_version"))
    assert version == head
