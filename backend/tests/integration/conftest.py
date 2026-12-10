from __future__ import annotations

import asyncio
import os
import re
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import asyncpg
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from alembic import command
from app.core.config import Settings
from app.db.registry import Base
from app.main import create_app
from app.modules.identity.bootstrap import bootstrap_organization
from app.modules.identity.models import Organization, User

BACKEND_ROOT = Path(__file__).resolve().parents[2]
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://marico:marico@127.0.0.1:5432/marico_test",
)
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/15")
TEST_SECRET = "test-secret-key-that-is-long-enough-123456"
TEST_PASSWORD = "CorrectHorseBatteryStaple9!"
ADMIN_EMAIL = "admin@marico-demo.com"


async def ensure_test_database() -> None:
    url = make_url(TEST_DATABASE_URL)
    if not url.database:
        raise RuntimeError("TEST_DATABASE_URL must include a database name")
    if not re.fullmatch(r"[A-Za-z0-9_]+", url.database):
        raise RuntimeError("Test database name must be alphanumeric/underscore")

    admin_url = url.set(database="postgres").render_as_string(hide_password=False)
    admin_url = admin_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    connection = await asyncpg.connect(admin_url)
    try:
        exists = await connection.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1",
            url.database,
        )
        if not exists:
            await connection.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await connection.close()


def run_migrations() -> None:
    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(config, "head")


@pytest.fixture(scope="session", autouse=True)
def prepared_database() -> Iterator[None]:
    asyncio.run(ensure_test_database())
    run_migrations()
    yield


async def truncate_all(engine: AsyncEngine) -> None:
    table_names = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {table_names} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def test_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        TEST_DATABASE_URL,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=0,
    )
    await truncate_all(engine)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
async def db_session(test_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest.fixture
def app_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        database_url=TEST_DATABASE_URL,
        redis_url=TEST_REDIS_URL,
        secret_key=TEST_SECRET,
        access_token_ttl_minutes=15,
        refresh_token_ttl_days=7,
        outbox_retry_base_seconds=1,
    )


@pytest.fixture
def client(app_settings: Settings) -> Iterator[TestClient]:
    application = create_app(app_settings)
    with TestClient(application) as test_client:
        yield test_client


@pytest.fixture
async def seeded_admin(db_session: AsyncSession) -> tuple[Organization, User]:
    organization, user = await bootstrap_organization(
        db_session,
        organization_name="MARICO Test Org",
        organization_slug="marico-test",
        admin_email=ADMIN_EMAIL,
        admin_password=TEST_PASSWORD,
        admin_full_name="Test Administrator",
    )
    await db_session.commit()
    return organization, user


def login(
    client: TestClient, email: str = ADMIN_EMAIL, password: str = TEST_PASSWORD
) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
