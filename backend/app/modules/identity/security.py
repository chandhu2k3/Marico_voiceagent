from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import Settings

_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)


class InvalidAccessTokenError(Exception):
    """Raised when an access token is missing, malformed or expired."""


@dataclass(frozen=True)
class AccessTokenClaims:
    user_id: UUID
    organization_id: UUID
    token_id: str
    expires_at: datetime


def hash_password(password: str) -> str:
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _PASSWORD_HASHER.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _PASSWORD_HASHER.check_needs_rehash(password_hash)


class TokenService:
    """Issues and validates short-lived access tokens.

    Refresh tokens are opaque, database-backed values handled by the identity
    service. Keeping access-token signing here makes it replaceable by an SSO
    provider later without changing domain modules.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._key = settings.secret_key.get_secret_value()

    @property
    def access_token_ttl_seconds(self) -> int:
        return self._settings.access_token_ttl_minutes * 60

    @property
    def refresh_token_ttl_seconds(self) -> int:
        return self._settings.refresh_token_ttl_days * 24 * 60 * 60

    def create_access_token(
        self,
        *,
        user_id: UUID,
        organization_id: UUID,
        now: datetime | None = None,
    ) -> tuple[str, datetime]:
        issued_at = now or datetime.now(UTC)
        expires_at = issued_at + timedelta(minutes=self._settings.access_token_ttl_minutes)
        payload = {
            "sub": str(user_id),
            "org": str(organization_id),
            "type": "access",
            "jti": uuid4().hex,
            "iat": issued_at,
            "exp": expires_at,
            "iss": self._settings.jwt_issuer,
            "aud": self._settings.jwt_audience,
        }
        token = jwt.encode(payload, self._key, algorithm=self._settings.jwt_algorithm)
        return token, expires_at

    def decode_access_token(self, token: str) -> AccessTokenClaims:
        try:
            payload = jwt.decode(
                token,
                self._key,
                algorithms=[self._settings.jwt_algorithm],
                audience=self._settings.jwt_audience,
                issuer=self._settings.jwt_issuer,
            )
        except jwt.InvalidTokenError as exc:
            raise InvalidAccessTokenError("Invalid or expired access token") from exc

        if payload.get("type") != "access":
            raise InvalidAccessTokenError("Token is not an access token")

        try:
            user_id = UUID(str(payload["sub"]))
            organization_id = UUID(str(payload["org"]))
            expires_at = datetime.fromtimestamp(float(payload["exp"]), tz=UTC)
            token_id = str(payload["jti"])
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidAccessTokenError("Access token claims are invalid") from exc

        return AccessTokenClaims(
            user_id=user_id,
            organization_id=organization_id,
            token_id=token_id,
            expires_at=expires_at,
        )
