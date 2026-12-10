from __future__ import annotations

from uuid import uuid4

import pytest

from app.core.config import Settings
from app.modules.voice.tickets import (
    InvalidVoiceTicketError,
    create_voice_ticket,
    decode_voice_ticket,
)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        secret_key="test-secret-key-that-is-long-enough-123456",
    )


def test_voice_ticket_is_scoped_to_session_user_and_org() -> None:
    settings = _settings()
    session_id = uuid4()
    user_id = uuid4()
    organization_id = uuid4()
    ticket, expires_at = create_voice_ticket(
        settings,
        session_id=session_id,
        user_id=user_id,
        organization_id=organization_id,
    )
    claims = decode_voice_ticket(settings, ticket)
    assert claims.session_id == session_id
    assert claims.user_id == user_id
    assert claims.organization_id == organization_id
    assert int(claims.expires_at.timestamp()) == int(expires_at.timestamp())


def test_voice_ticket_rejects_tampering() -> None:
    settings = _settings()
    ticket, _ = create_voice_ticket(
        settings,
        session_id=uuid4(),
        user_id=uuid4(),
        organization_id=uuid4(),
    )
    with pytest.raises(InvalidVoiceTicketError):
        decode_voice_ticket(settings, ticket + "x")
