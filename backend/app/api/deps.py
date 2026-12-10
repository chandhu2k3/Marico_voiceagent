from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.errors import APIError
from app.modules.identity.schemas import Principal
from app.modules.identity.security import (
    InvalidAccessTokenError,
    TokenService,
)
from app.modules.identity.service import load_principal

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    settings = getattr(request.app.state, "settings", None)
    if not isinstance(settings, Settings):
        msg = "Application settings are not configured"
        raise RuntimeError(msg)
    return settings


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    factory = getattr(request.app.state, "session_factory", None)
    if not isinstance(factory, async_sessionmaker):
        msg = "Database session factory is not configured"
        raise RuntimeError(msg)
    return factory


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory = get_session_factory(request)
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def get_current_principal(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(_bearer_scheme),
    ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise APIError(
            status_code=401,
            code="authentication_required",
            message="A bearer access token is required",
        )

    token_service = TokenService(settings)
    try:
        claims = token_service.decode_access_token(credentials.credentials)
    except InvalidAccessTokenError as exc:
        raise APIError(
            status_code=401,
            code="invalid_access_token",
            message="The access token is invalid or expired",
        ) from exc

    principal = await load_principal(
        session,
        user_id=claims.user_id,
        organization_id=claims.organization_id,
    )
    if principal is None:
        raise APIError(
            status_code=401,
            code="invalid_access_token",
            message="The access token no longer identifies an active user",
        )

    request.state.principal = principal
    return principal


PrincipalDependency = Annotated[Principal, Depends(get_current_principal)]


def require_permissions(
    *required_permissions: str,
) -> Callable[[Principal], Coroutine[Any, Any, Principal]]:
    async def dependency(
        principal: Annotated[Principal, Depends(get_current_principal)],
    ) -> Principal:
        missing = sorted(set(required_permissions) - set(principal.permissions))
        if missing:
            raise APIError(
                status_code=403,
                code="permission_denied",
                message="The authenticated user lacks a required permission",
                details={"missing_permissions": missing},
            )
        return principal

    return dependency


def get_idempotency_key(
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> str:
    if idempotency_key is None or not idempotency_key.strip():
        raise APIError(
            status_code=400,
            code="idempotency_key_required",
            message="Idempotency-Key header is required for this operation",
        )
    key = idempotency_key.strip()
    if len(key) > 128:
        raise APIError(
            status_code=400,
            code="invalid_idempotency_key",
            message="Idempotency-Key must be at most 128 characters",
        )
    return key
