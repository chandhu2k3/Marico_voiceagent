from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.modules.identity.security import (
    InvalidAccessTokenError,
    TokenService,
    hash_password,
    verify_password,
)


def test_argon2id_hash_and_verify() -> None:
    password = "CorrectHorseBatteryStaple9!"
    password_hash = hash_password(password)

    assert password_hash.startswith("$argon2id$")
    assert password not in password_hash
    assert verify_password(password, password_hash) is True
    assert verify_password("wrong-password", password_hash) is False


def test_access_token_roundtrip() -> None:
    settings = Settings(_env_file=None, secret_key="test-secret-key-that-is-long-enough-123456")
    service = TokenService(settings)
    user_id = uuid4()
    organization_id = uuid4()

    token, expires_at = service.create_access_token(
        user_id=user_id,
        organization_id=organization_id,
    )
    claims = service.decode_access_token(token)

    assert claims.user_id == user_id
    assert claims.organization_id == organization_id
    assert abs((claims.expires_at - expires_at).total_seconds()) < 1
    assert claims.token_id


def test_expired_access_token_is_rejected() -> None:
    settings = Settings(_env_file=None, secret_key="test-secret-key-that-is-long-enough-123456")
    service = TokenService(settings)
    token, _ = service.create_access_token(
        user_id=uuid4(),
        organization_id=uuid4(),
        now=datetime.now(UTC) - timedelta(minutes=30),
    )

    with pytest.raises(InvalidAccessTokenError):
        service.decode_access_token(token)


def test_tampered_access_token_is_rejected() -> None:
    settings = Settings(_env_file=None, secret_key="test-secret-key-that-is-long-enough-123456")
    service = TokenService(settings)
    token, _ = service.create_access_token(
        user_id=uuid4(),
        organization_id=uuid4(),
    )

    with pytest.raises(InvalidAccessTokenError):
        service.decode_access_token(f"{token[:-2]}xx")


def test_short_secret_is_rejected() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(_env_file=None, secret_key="too-short")
