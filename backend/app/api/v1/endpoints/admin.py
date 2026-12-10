from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_app_settings,
    get_db_session,
    get_idempotency_key,
    require_permissions,
)
from app.core.config import Settings
from app.core.errors import APIError
from app.modules.audit.service import record_event
from app.modules.identity.constants import OUTBOX_READ, USERS_CREATE, USERS_READ
from app.modules.identity.schemas import CreateUserRequest, Principal, UserSummary
from app.modules.identity.service import (
    create_user_with_audit_safe_catch,
    get_user_in_organization,
    list_users,
    user_summary,
)
from app.modules.platform import idempotency, outbox
from app.modules.platform.models import OutboxEvent
from app.modules.platform.schemas import OutboxEventRead

router = APIRouter(prefix="/admin", tags=["admin"])

_USERS_READ = Depends(require_permissions(USERS_READ))
_USERS_CREATE = Depends(require_permissions(USERS_CREATE))
_OUTBOX_READ = Depends(require_permissions(OUTBOX_READ))


@router.get(
    "/users",
    response_model=list[UserSummary],
    summary="List users in the current organisation",
)
async def list_organization_users(
    principal: Annotated[Principal, _USERS_READ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[UserSummary]:
    users = await list_users(
        session,
        organization_id=principal.organization_id,
        limit=limit,
        offset=offset,
    )
    return [user_summary(user) for user in users]


@router.get(
    "/users/{user_id}",
    response_model=UserSummary,
    summary="Read a user in the current organisation",
)
async def get_organization_user(
    user_id: UUID,
    principal: Annotated[Principal, _USERS_READ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserSummary:
    user = await get_user_in_organization(
        session,
        organization_id=principal.organization_id,
        user_id=user_id,
    )
    if user is None:
        raise APIError(
            status_code=404,
            code="user_not_found",
            message="User not found",
        )
    return user_summary(user)


@router.post(
    "/users",
    response_model=UserSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Create a user in the current organisation",
)
async def create_organization_user(
    payload: CreateUserRequest,
    request: Request,
    principal: Annotated[Principal, _USERS_CREATE],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    idempotency_key: Annotated[str, Depends(get_idempotency_key)],
) -> JSONResponse:
    request_payload = payload.model_dump(mode="json")
    claim = await idempotency.begin(
        session,
        settings=settings,
        organization_id=principal.organization_id,
        scope="admin.users.create",
        key=idempotency_key,
        payload=request_payload,
    )
    if claim.replayed:
        return JSONResponse(
            status_code=claim.response_status or status.HTTP_201_CREATED,
            content=claim.response_body or {},
            headers={"Idempotency-Replayed": "true"},
        )

    try:
        user = await create_user_with_audit_safe_catch(
            session,
            organization_id=principal.organization_id,
            request=payload,
        )
        summary = user_summary(user)
        response_body: dict[str, Any] = jsonable_encoder(summary)

        await record_event(
            session,
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            action="user.created",
            entity_type="user",
            entity_id=str(user.id),
            after=response_body,
            request=request,
        )
        await outbox.enqueue(
            session,
            organization_id=principal.organization_id,
            event_type="user.created",
            aggregate_type="user",
            aggregate_id=str(user.id),
            payload=response_body,
        )
        await idempotency.complete(
            session,
            claim=claim,
            response_status=status.HTTP_201_CREATED,
            response_body=response_body,
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise

    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content=response_body,
    )


@router.get(
    "/outbox-events",
    response_model=list[OutboxEventRead],
    summary="List outbox events in the current organisation",
)
async def list_outbox_events(
    principal: Annotated[Principal, _OUTBOX_READ],
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[OutboxEventRead]:
    events = await session.scalars(
        select(OutboxEvent)
        .where(OutboxEvent.organization_id == principal.organization_id)
        .order_by(OutboxEvent.created_at.desc(), OutboxEvent.id)
        .limit(limit)
        .offset(offset)
    )
    return [
        OutboxEventRead(
            id=event.id,
            event_id=event.event_id,
            organization_id=event.organization_id,
            event_type=event.event_type,
            aggregate_type=event.aggregate_type,
            aggregate_id=event.aggregate_id,
            payload=event.payload,
            status=event.status,
            attempts=event.attempts,
            available_at=event.available_at,
            last_error=event.last_error,
            created_at=event.created_at,
            processed_at=event.processed_at,
        )
        for event in events.all()
    ]
