from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    PrincipalDependency,
    get_app_settings,
    get_db_session,
)
from app.core.config import Settings
from app.core.errors import APIError
from app.modules.audit.service import record_event
from app.modules.identity.schemas import (
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    Principal,
    RefreshRequest,
    TokenResponse,
)
from app.modules.identity.security import TokenService
from app.modules.identity.service import (
    authenticate_user,
    issue_refresh_token,
    revoke_refresh_token,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate with email and password",
)
async def login(
    payload: LoginRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> TokenResponse:
    user = await authenticate_user(
        session,
        email=payload.email,
        password=payload.password,
    )
    if user is None:
        await record_event(
            session,
            organization_id=None,
            actor_user_id=None,
            action="auth.login_failed",
            entity_type="user",
            after={"reason": "invalid_credentials"},
            actor_type="anonymous",
            request=request,
        )
        await session.commit()
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="invalid_credentials",
            message="Invalid email or password",
        )

    token_service = TokenService(settings)
    access_token, _ = token_service.create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
    )
    refresh_token, _ = await issue_refresh_token(
        session,
        settings=settings,
        user=user,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )

    await record_event(
        session,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        action="auth.login_succeeded",
        entity_type="user",
        entity_id=str(user.id),
        after={"method": "password"},
        request=request,
    )
    await session.commit()

    return TokenResponse(
        access_token=access_token,
        expires_in=token_service.access_token_ttl_seconds,
        refresh_token=refresh_token,
        refresh_expires_in=token_service.refresh_token_ttl_seconds,
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate a refresh token and issue a new access token",
)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> TokenResponse:
    user, refresh_token, _ = await rotate_refresh_token(
        session,
        settings=settings,
        raw_token=payload.refresh_token,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    token_service = TokenService(settings)
    access_token, _ = token_service.create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
    )
    await record_event(
        session,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        action="auth.refresh_succeeded",
        entity_type="user",
        entity_id=str(user.id),
        request=request,
    )
    await session.commit()

    return TokenResponse(
        access_token=access_token,
        expires_in=token_service.access_token_ttl_seconds,
        refresh_token=refresh_token,
        refresh_expires_in=token_service.refresh_token_ttl_seconds,
    )


@router.post(
    "/logout",
    response_model=LogoutResponse,
    summary="Revoke a refresh token",
)
async def logout(
    payload: LogoutRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> LogoutResponse:
    await revoke_refresh_token(session, raw_token=payload.refresh_token)
    await session.commit()
    return LogoutResponse()


@router.get(
    "/me",
    response_model=Principal,
    summary="Return the authenticated principal",
)
async def me(principal: PrincipalDependency) -> Principal:
    return principal
