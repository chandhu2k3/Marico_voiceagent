from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.constants import PERMISSIONS, ROLE_DEFINITIONS
from app.modules.identity.models import (
    Organization,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.modules.identity.security import hash_password


async def ensure_permissions(session: AsyncSession) -> dict[str, Permission]:
    existing = {
        permission.code: permission
        for permission in (await session.scalars(select(Permission))).all()
    }
    for code, description in PERMISSIONS.items():
        if code not in existing:
            permission = Permission(code=code, description=description)
            session.add(permission)
            existing[code] = permission
    await session.flush()
    return existing


async def ensure_roles(
    session: AsyncSession,
    *,
    organization_id: UUID,
) -> dict[str, Role]:
    permissions = await ensure_permissions(session)
    existing = {
        role.code: role
        for role in (
            await session.scalars(select(Role).where(Role.organization_id == organization_id))
        ).all()
    }
    existing_links: set[tuple[UUID, UUID]] = {
        (row.role_id, row.permission_id)
        for row in (
            await session.execute(
                select(RolePermission.role_id, RolePermission.permission_id).where(
                    RolePermission.organization_id == organization_id
                )
            )
        ).all()
    }

    for code, definition in ROLE_DEFINITIONS.items():
        role = existing.get(code)
        if role is None:
            role = Role(
                organization_id=organization_id,
                code=definition.code,
                name=definition.name,
                description=definition.description,
            )
            session.add(role)
            await session.flush()
            existing[code] = role

        for permission_code in definition.permissions:
            permission = permissions[permission_code]
            link_key = (role.id, permission.id)
            if link_key not in existing_links:
                session.add(
                    RolePermission(
                        organization_id=organization_id,
                        role_id=role.id,
                        permission_id=permission.id,
                    )
                )
                existing_links.add(link_key)
        await session.flush()

    return existing


async def get_or_create_organization(
    session: AsyncSession,
    *,
    name: str,
    slug: str,
) -> Organization:
    normalized_slug = slug.strip().lower()
    organization = await session.scalar(
        select(Organization).where(Organization.slug == normalized_slug)
    )
    if organization is not None:
        return organization

    organization = Organization(name=name.strip(), slug=normalized_slug)
    session.add(organization)
    await session.flush()
    return organization


async def bootstrap_organization(
    session: AsyncSession,
    *,
    organization_name: str,
    organization_slug: str,
    admin_email: str,
    admin_password: str,
    admin_full_name: str,
) -> tuple[Organization, User]:
    organization = await get_or_create_organization(
        session,
        name=organization_name,
        slug=organization_slug,
    )
    roles = await ensure_roles(session, organization_id=organization.id)

    email = admin_email.strip().lower()
    user = await session.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            organization_id=organization.id,
            email=email,
            full_name=admin_full_name.strip(),
            password_hash=hash_password(admin_password),
            is_active=True,
        )
        session.add(user)
        await session.flush()
    elif user.organization_id != organization.id:
        msg = "Admin email already belongs to another organisation"
        raise ValueError(msg)

    existing_link = await session.scalar(
        select(UserRole.id).where(
            UserRole.organization_id == organization.id,
            UserRole.user_id == user.id,
            UserRole.role_id == roles["admin"].id,
        )
    )
    if existing_link is None:
        session.add(
            UserRole(
                organization_id=organization.id,
                user_id=user.id,
                role_id=roles["admin"].id,
            )
        )
        await session.flush()

    return organization, user
