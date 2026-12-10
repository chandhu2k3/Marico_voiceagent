from __future__ import annotations

from typing import Any
from uuid import UUID

import structlog
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditEvent

logger = structlog.get_logger(__name__)


async def record_event(
    session: AsyncSession,
    *,
    organization_id: UUID | None,
    actor_user_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    actor_type: str = "user",
    request: Request | None = None,
) -> AuditEvent:
    context = structlog.contextvars.get_contextvars()
    request_id = context.get("request_id")
    ip_address = None
    user_agent = None
    if request is not None:
        if request.client is not None:
            ip_address = request.client.host
        user_agent = request.headers.get("user-agent")

    event = AuditEvent(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before=before,
        after=after,
        request_id=str(request_id) if request_id else None,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    session.add(event)
    await session.flush()
    return event


async def list_events(
    session: AsyncSession,
    *,
    organization_id: UUID,
    limit: int,
    offset: int,
    action: str | None = None,
    entity_type: str | None = None,
) -> list[AuditEvent]:
    statement = (
        select(AuditEvent)
        .where(AuditEvent.organization_id == organization_id)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id)
        .limit(limit)
        .offset(offset)
    )
    if action is not None:
        statement = statement.where(AuditEvent.action == action)
    if entity_type is not None:
        statement = statement.where(AuditEvent.entity_type == entity_type)
    result = await session.scalars(statement)
    return list(result.all())
