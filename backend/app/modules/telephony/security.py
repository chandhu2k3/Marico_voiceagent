from __future__ import annotations

import base64
import hashlib
import hmac
import time
from typing import Any
from uuid import UUID

import jwt

from app.core.config import Settings

TELEPHONY_TOKEN_TYPE = "telephony_media"
TELEPHONY_OUTBOUND_TOKEN_TYPE = "telephony_outbound_answer"


class InvalidTelephonyTokenError(RuntimeError):
    pass


def twilio_signature_is_valid(
    *,
    url: str,
    params: dict[str, str],
    signature: str,
    auth_token: str,
) -> bool:
    payload = url + "".join(f"{key}{params[key]}" for key in sorted(params))
    digest = hmac.new(auth_token.encode("utf-8"), payload.encode("utf-8"), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode("ascii")
    return hmac.compare_digest(expected, signature)


def create_media_token(
    settings: Settings,
    *,
    session_id: UUID,
    organization_id: UUID,
    ttl_seconds: int = 1800,
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "sub": str(session_id),
        "org": str(organization_id),
        "type": TELEPHONY_TOKEN_TYPE,
        "iat": now,
        "exp": now + ttl_seconds,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    return jwt.encode(
        payload, settings.secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )


def decode_media_token(settings: Settings, token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
    except jwt.PyJWTError as exc:
        raise InvalidTelephonyTokenError("Invalid telephony media token") from exc
    if payload.get("type") != TELEPHONY_TOKEN_TYPE:
        raise InvalidTelephonyTokenError("Wrong telephony token type")
    return payload


def create_outbound_answer_token(
    settings: Settings,
    *,
    session_id: UUID,
    organization_id: UUID,
    ttl_seconds: int = 600,
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "sub": str(session_id),
        "org": str(organization_id),
        "type": TELEPHONY_OUTBOUND_TOKEN_TYPE,
        "iat": now,
        "exp": now + ttl_seconds,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    return jwt.encode(
        payload, settings.secret_key.get_secret_value(), algorithm=settings.jwt_algorithm
    )


def decode_outbound_answer_token(settings: Settings, token: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
        )
    except jwt.PyJWTError as exc:
        raise InvalidTelephonyTokenError("Invalid outbound answer token") from exc
    if payload.get("type") != TELEPHONY_OUTBOUND_TOKEN_TYPE:
        raise InvalidTelephonyTokenError("Wrong outbound token type")
    return payload
