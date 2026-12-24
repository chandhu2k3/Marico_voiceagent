from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_safe_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.synthetic_dataset_lock is True
    assert settings.allow_real_calls is False
    assert settings.call_recording_enabled is False
    assert settings.recording_policy_approved is False
    assert settings.telephony_adapter == "mock"
    assert settings.voice_adapter == "mock"
    assert settings.llm_adapter == "mock"
    assert settings.oms_adapter == "simulated"
    assert settings.default_timezone == "Asia/Kolkata"
    assert settings.default_currency == "INR"
    assert settings.database_url == "postgresql+asyncpg://marico:marico@127.0.0.1:5432/marico"
    assert settings.redis_url == "redis://127.0.0.1:6379/0"
    assert settings.redis_enabled is True
    assert settings.database_connect_timeout_seconds == 5
    assert settings.redis_connect_timeout_seconds == 5


def test_database_url_is_normalized_to_asyncpg() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/marico",
    )

    assert settings.database_url == "postgresql+asyncpg://user:pass@localhost:5432/marico"


def test_database_url_strips_libpq_only_query_parameters() -> None:
    settings = Settings(
        _env_file=None,
        database_url=(
            "postgresql://user:pass@example.neon.tech/neondb"
            "?sslmode=require&channel_binding=require&application_name=marico"
        ),
    )

    assert settings.database_url == (
        "postgresql+asyncpg://user:pass@example.neon.tech/neondb?application_name=marico"
    )


def test_recording_requires_policy_approval() -> None:
    with pytest.raises(ValidationError, match="RECORDING_POLICY_APPROVED"):
        Settings(
            _env_file=None,
            call_recording_enabled=True,
            recording_policy_approved=False,
        )


def test_production_requires_non_default_secret() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, app_env="production")


def test_cors_origins_are_split_and_trimmed() -> None:
    settings = Settings(
        _env_file=None,
        cors_origins="http://localhost:3000, https://sales.example.com",
    )

    assert settings.cors_origin_list == [
        "http://localhost:3000",
        "https://sales.example.com",
    ]


def test_invalid_log_level_is_rejected() -> None:
    with pytest.raises(ValidationError, match="LOG_LEVEL"):
        Settings(_env_file=None, log_level="verbose")
