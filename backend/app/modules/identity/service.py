from __future__ import annotations

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import Settings
from app.core.errors import APIError
from app.modules.identity.models import (
    Organization,
    Permission,
    RefreshToken,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.modules.identity.schemas import CreateUserRequest, Principal, UserSummary
from app.modules.identity.security import hash_password, verify_password


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(select(User).where(User.email == normalize_email(email)))


async def authenticate_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
) -> User | None:
    user = await get_user_by_email(session, email)
    if user is None or not user.is_active:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user


async def load_principal(
    session: AsyncSession,
    *,
    user_id: UUID,
    organization_id: UUID,
) -> Principal | None:
    user = await session.get(User, user_id)
    if user is None or not user.is_active or user.organization_id != organization_id:
        return None

    organization = await session.get(Organization, organization_id)
    if organization is None or not organization.is_active:
        return None

    role_rows = await session.execute(
        select(Role.code)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(
            UserRole.user_id == user.id,
            UserRole.organization_id == organization_id,
            Role.organization_id == organization_id,
        )
    )
    permission_rows = await session.execute(
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(
            UserRole.user_id == user.id,
            UserRole.organization_id == organization_id,
            RolePermission.organization_id == organization_id,
        )
        .distinct()
    )

    return Principal(
        user_id=user.id,
        organization_id=organization_id,
        organization_name=organization.name,
        organization_slug=organization.slug,
        email=user.email,
        full_name=user.full_name,
        roles=sorted(role_rows.scalars().all()),
        permissions=sorted(permission_rows.scalars().all()),
    )


async def role_codes_for_user(
    session: AsyncSession,
    *,
    user_id: UUID,
    organization_id: UUID,
) -> list[str]:
    rows = await session.execute(
        select(Role.code)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(
            UserRole.user_id == user_id,
            UserRole.organization_id == organization_id,
            Role.organization_id == organization_id,
        )
    )
    return sorted(rows.scalars().all())


async def list_users(
    session: AsyncSession,
    *,
    organization_id: UUID,
    limit: int,
    offset: int,
) -> list[User]:
    result = await session.scalars(
        select(User)
        .where(User.organization_id == organization_id)
        .options(selectinload(User.role_links))
        .order_by(User.created_at, User.id)
        .limit(limit)
        .offset(offset)
    )
    return list(result.all())


async def get_user_in_organization(
    session: AsyncSession,
    *,
    organization_id: UUID,
    user_id: UUID,
) -> User | None:
    return await session.scalar(
        select(User)
        .where(User.id == user_id, User.organization_id == organization_id)
        .options(selectinload(User.role_links))
    )


async def create_user(
    session: AsyncSession,
    *,
    organization_id: UUID,
    request: CreateUserRequest,
) -> User:
    email = normalize_email(request.email)
    existing = await session.scalar(select(User.id).where(User.email == email))
    if existing is not None:
        raise APIError(
            status_code=409,
            code="email_conflict",
            message="A user with this email already exists",
        )

    roles: list[Role] = []
    if request.role_codes:
        roles = list(
            (
                await session.scalars(
                    select(Role).where(
                        Role.organization_id == organization_id,
                        Role.code.in_(set(request.role_codes)),
                    )
                )
            ).all()
        )
        found = {role.code for role in roles}
        missing = sorted(set(request.role_codes) - found)
        if missing:
            raise APIError(
                status_code=400,
                code="invalid_role",
                message="One or more roles are not available in this organisation",
                details={"missing": missing},
            )

    user = User(
        organization_id=organization_id,
        email=email,
        full_name=request.full_name.strip(),
        password_hash=hash_password(request.password),
        is_active=request.is_active,
    )
    session.add(user)
    await session.flush()

    for role in roles:
        session.add(
            UserRole(
                organization_id=organization_id,
                user_id=user.id,
                role_id=role.id,
            )
        )
    await session.flush()

    loaded = await get_user_in_organization(
        session,
        organization_id=organization_id,
        user_id=user.id,
    )
    if loaded is None:  # pragma: no cover - defensive
        raise APIError(
            status_code=500,
            code="user_creation_failed",
            message="The user could not be loaded after creation",
        )
    return loaded


def user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=user.id,
        organization_id=user.organization_id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        roles=sorted(link.role.code for link in user.role_links),
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _hash_refresh_token(raw_token: str) -> str:
    return sha256(raw_token.encode("utf-8")).hexdigest()


async def issue_refresh_token(
    session: AsyncSession,
    *,
    settings: Settings,
    user: User,
    user_agent: str | None,
    ip_address: str | None,
) -> tuple[str, RefreshToken]:
    raw_token = token_urlsafe(48)
    token = RefreshToken(
        organization_id=user.organization_id,
        user_id=user.id,
        token_hash=_hash_refresh_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_ttl_days),
        user_agent=user_agent,
        ip_address=ip_address,
    )
    session.add(token)
    await session.flush()
    return raw_token, token


async def rotate_refresh_token(
    session: AsyncSession,
    *,
    settings: Settings,
    raw_token: str,
    user_agent: str | None,
    ip_address: str | None,
) -> tuple[User, str, RefreshToken]:
    token_hash = _hash_refresh_token(raw_token)
    token = await session.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    )
    now = datetime.now(UTC)

    if token is None or token.revoked_at is not None or token.expires_at <= now:
        raise APIError(
            status_code=401,
            code="invalid_refresh_token",
            message="The refresh token is invalid or expired",
        )

    user = await session.get(User, token.user_id)
    if user is None or not user.is_active or user.organization_id != token.organization_id:
        raise APIError(
            status_code=401,
            code="invalid_refresh_token",
            message="The refresh token is invalid or expired",
        )

    token.revoked_at = now
    token.last_used_at = now
    new_raw, new_token = await issue_refresh_token(
        session,
        settings=settings,
        user=user,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    token.replaced_by_token_id = new_token.id
    await session.flush()
    return user, new_raw, new_token


async def revoke_refresh_token(session: AsyncSession, *, raw_token: str) -> None:
    token_hash = _hash_refresh_token(raw_token)
    token = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if token is not None and token.revoked_at is None:
        token.revoked_at = datetime.now(UTC)


async def create_user_with_audit_safe_catch(
    session: AsyncSession,
    *,
    organization_id: UUID,
    request: CreateUserRequest,
) -> User:
    """Create a user and translate a concurrent unique-email conflict."""

    try:
        return await create_user(session, organization_id=organization_id, request=request)
    except IntegrityError as exc:
        raise APIError(
            status_code=409,
            code="email_conflict",
            message="A user with this email already exists",
        ) from exc
