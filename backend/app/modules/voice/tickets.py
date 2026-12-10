from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from app.core.config import Settings

VOICE_TICKET_TYPE = "voice_realtime"


class InvalidVoiceTicketError(Exception):
    pass


@dataclass(frozen=True)
class VoiceTicketClaims:
    session_id: UUID
    user_id: UUID
    organization_id: UUID
    expires_at: datetime


def create_voice_ticket(
    settings: Settings,
    *,
    session_id: UUID,
    user_id: UUID,
    organization_id: UUID,
    now: datetime | None = None,
) -> tuple[str, datetime]:
    issued_at = now or datetime.now(UTC)
    expires_at = issued_at + timedelta(seconds=settings.voice_realtime_ticket_ttl_seconds)
    payload = {
        "sub": str(session_id),
        "usr": str(user_id),
        "org": str(organization_id),
        "type": VOICE_TICKET_TYPE,
        "iat": issued_at,
        "exp": expires_at,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    token = jwt.encode(
        payload,
        settings.secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    return token, expires_at


def decode_voice_ticket(settings: Settings, ticket: str) -> VoiceTicketClaims:
    try:
        payload = jwt.decode(
            ticket,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
        if payload.get("type") != VOICE_TICKET_TYPE:
            raise InvalidVoiceTicketError("Wrong ticket type")
        return VoiceTicketClaims(
            session_id=UUID(str(payload["sub"])),
            user_id=UUID(str(payload["usr"])),
            organization_id=UUID(str(payload["org"])),
            expires_at=datetime.fromtimestamp(float(payload["exp"]), tz=UTC),
        )
    except (jwt.PyJWTError, KeyError, TypeError, ValueError) as exc:
        raise InvalidVoiceTicketError("Invalid or expired voice ticket") from exc
